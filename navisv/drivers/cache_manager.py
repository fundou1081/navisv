"""
navisv 磁盘缓存管理器

基于 SQLite 的编译结果缓存，避免重复解析相同的 RTL 文件。
缓存 Key: 源文件**字节内容**的 MD5 hash
    (files + include_dirs 下的头文件内容 + defines + params + single_unit)

C6: 不再用 mtime/size 作为内容证据——`touch` 会误判 MISS，内容变化而
mtime/size 不变会误判 HIT。缓存命中只由影响编译结果的字节决定。

使用方式:
    # 构建时自动使用缓存 (默认开启)
    dd = DesignDriver(['design.sv'])
    dd.build()  # 第一次慢, 后续秒级

    # 显式控制缓存
    dd = DesignDriver(['design.sv'], cache=True)
    dd.build()
    dd.persist_cache()  # 保存到 ~/.cache/navisv/cache.db

    # 强制重新解析
    dd = DesignDriver(['design.sv'], cache=False)
    dd.build()  # 不读取也不写入缓存

    # 清除缓存
    CacheManager.clear_cache()
    CacheManager.clear_cache('design.sv')
"""

import os
import sqlite3
import json
import hashlib
import pickle
import tempfile
from typing import Dict, List, Optional, Any
from pathlib import Path
from dataclasses import dataclass, field

from navisv.config import CACHE_DIR


@dataclass
class CacheEntry:
    """缓存条目"""
    cache_key: str           # hash of source content
    source_key: str           # 源文件列表的 hash
    files: str               # 源文件列表 (JSON)
    include_dirs: str        # include 目录 (JSON)
    defines: str             # 宏定义 (JSON)
    mtime: float             # 仅元数据：写入时记录，不参与命中判定（C6）
    ast_json: str           # AST JSON 文件路径
    netlist_json: str        # Netlist JSON 文件路径
    graph_data: bytes        # 序列化后的图数据 (pickle)
    created_at: float         # 缓存创建时间


class CacheManager:
    """
    SQLite 缓存管理器

    数据库结构:
        cache_entries:
            cache_key TEXT PRIMARY KEY  -- hash of everything that affects compilation
            source_key TEXT           -- hash of just source files
            files TEXT                -- JSON list of source files
            include_dirs TEXT         -- JSON list of include dirs
            defines TEXT              -- JSON dict of defines
            mtime REAL                -- 仅元数据；命中判定只用 source_key 内容 hash
            ast_json TEXT             -- path to AST JSON (in cache dir)
            netlist_json TEXT         -- path to Netlist JSON (in cache dir)
            graph_data BLOB          -- pickled DesignGraph data
            created_at REAL          -- creation timestamp
    """

    _db_path: str = os.path.join(os.path.expanduser(CACHE_DIR), 'cache.db')
    _cache_dir: str = os.path.expanduser(CACHE_DIR)

    @classmethod
    def _ensure_dirs(cls):
        os.makedirs(cls._cache_dir, exist_ok=True)
        os.makedirs(os.path.join(cls._cache_dir, 'jsons'), exist_ok=True)

    @classmethod
    def _get_db(cls) -> sqlite3.Connection:
        cls._ensure_dirs()
        conn = sqlite3.connect(cls._db_path, timeout=30)
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA busy_timeout=30000')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS cache_entries (
                cache_key TEXT PRIMARY KEY,
                source_key TEXT NOT NULL,
                files TEXT NOT NULL,
                include_dirs TEXT,
                defines TEXT,
                mtime REAL,
                ast_json TEXT,
                netlist_json TEXT,
                graph_data BLOB,
                created_at REAL
            )
        ''')
        conn.execute('''
            CREATE INDEX IF NOT EXISTS idx_source_key ON cache_entries(source_key)
        ''')
        conn.execute('''
            CREATE INDEX IF NOT EXISTS idx_created_at ON cache_entries(created_at)
        ''')
        return conn

    # ── Key 生成 ───────────────────────────────────────────────────────────

    @staticmethod
    def _hash_path_content(h, path: str) -> None:
        """把路径标识 + 文件字节喂进 hash；不读 mtime/size。"""
        h.update(b'path:')
        h.update(path.encode('utf-8', errors='replace'))
        if not os.path.isfile(path):
            h.update(b':missing')
            return
        h.update(b':content:')
        with open(path, 'rb') as fh:
            for chunk in iter(lambda: fh.read(65536), b''):
                h.update(chunk)
        h.update(b':end')

    @classmethod
    def _compute_source_key(cls, files: List[str]) -> str:
        """源文件内容 hash（不做 mtime/size 快速检查，C6）。"""
        h = hashlib.md5()
        for f in sorted(files):
            cls._hash_path_content(h, f)
        return h.hexdigest()

    @classmethod
    def _hash_include_dirs(cls, h, include_dirs: List[str]) -> None:
        """include 目录下所有 SV/头文件的内容也是编译输入，必须进 key。"""
        for d in sorted(include_dirs or []):
            h.update(b'include:')
            h.update(d.encode('utf-8', errors='replace'))
            if not os.path.isdir(d):
                h.update(b':missing')
                continue
            headers = sorted(
                str(p) for p in Path(d).rglob('*')
                if p.is_file() and p.suffix.lower() in ('.sv', '.svh', '.v', '.vh')
            )
            for header in headers:
                cls._hash_path_content(h, header)

    @staticmethod
    def _hash_filelist(h, filelist: Optional[str]) -> None:
        """filelist 本身就是编译输入：文本 + 其中列出的源文件字节都要进 key。

        修复真实语料发现的严重串设计问题：filelist 模式下 files=[]，
        旧 key 对所有设计都相同，会错误命中另一个设计的 DesignGraph。
        """
        if not filelist:
            return
        h.update(b'filelist:')
        if not os.path.isfile(filelist):
            h.update(b':missing')
            return
        h.update(b':content:')
        with open(filelist, 'rb') as fh:
            content = fh.read()
        h.update(content)
        h.update(b':end')
        base = os.path.dirname(os.path.abspath(filelist))
        for raw in content.decode('utf-8', errors='replace').splitlines():
            entry = raw.strip()
            if not entry or entry.startswith(('+', '-', '//', '#')):
                continue
            path = entry if os.path.isabs(entry) else os.path.join(base, entry)
            if os.path.isfile(path):
                CacheManager._hash_path_content(h, path)

    @classmethod
    def _compute_cache_key(
        cls,
        files: List[str],
        include_dirs: List[str],
        defines: Dict[str, str],
        params: Dict[str, str],
        single_unit: bool = False,
        filelist: Optional[str] = None,
    ) -> str:
        """基于所有影响编译结果的**字节内容**的 hash（C6/P11）。"""
        h = hashlib.md5()
        # v3：加入 filelist 内容与解析算法版本；代码变更后旧图不再复用。
        h.update(b'navisv-cache-v3:')
        for f in sorted(files):
            cls._hash_path_content(h, f)
        cls._hash_include_dirs(h, list(include_dirs or []))
        cls._hash_filelist(h, filelist)
        for k, v in sorted((defines or {}).items()):
            h.update(f"define:{k}={v}".encode())
        for k, v in sorted((params or {}).items()):
            h.update(f"param:{k}={v}".encode())
        # 编译单元模式会改变预处理语义，必须进入 key
        h.update(f"single_unit={bool(single_unit)}".encode())
        return h.hexdigest()

    # ── 缓存查找 ────────────────────────────────────────────────────────────

    @classmethod
    def get(cls, files: List[str], include_dirs: List[str],
            defines: Dict[str, str], params: Dict[str, str],
            single_unit: bool = False,
            filelist: Optional[str] = None) -> Optional[CacheEntry]:
        """
        查找缓存条目

        Returns:
            CacheEntry 如果缓存命中且源文件内容一致
            None 如果缓存未命中或源文件内容变化
        """
        cache_key = cls._compute_cache_key(
            files, include_dirs, defines, params, single_unit, filelist)
        source_key = cls._compute_source_key(files)

        conn = cls._get_db()
        try:
            row = conn.execute(
                'SELECT * FROM cache_entries WHERE cache_key = ?',
                (cache_key,)
            ).fetchone()

            if not row:
                return None

            # C6: 用内容 hash 复核，不用 mtime/size
            current_source_key = cls._compute_source_key(files)
            if current_source_key != row[1]:  # source_key column
                # 源文件内容变化, 删除旧条目
                cls._delete_entry(cache_key)
                return None

            entry = CacheEntry(
                cache_key=row[0],
                source_key=row[1],
                files=row[2],
                include_dirs=row[3],
                defines=row[4],
                mtime=row[5],
                ast_json=row[6],
                netlist_json=row[7],
                graph_data=row[8],
                created_at=row[9],
            )
            return entry
        finally:
            conn.close()

    # ── 缓存写入 ───────────────────────────────────────────────────────────

    @classmethod
    def put(cls, files: List[str], include_dirs: List[str],
            defines: Dict[str, str], params: Dict[str, str],
            ast_json: str, netlist_json: str,
            graph_data: bytes, created_at: float,
            single_unit: bool = False,
            filelist: Optional[str] = None) -> str:
        """
        保存缓存条目
        """
        cache_key = cls._compute_cache_key(
            files, include_dirs, defines, params, single_unit, filelist)
        source_key = cls._compute_source_key(files)

        # C6/F6: 仅记录元数据供人工排查，不参与命中判定
        mtime = 0.0
        for f in files:
            if os.path.isfile(f):
                mtime = max(mtime, os.stat(f).st_mtime)

        conn = cls._get_db()
        try:
            conn.execute('''
                INSERT OR REPLACE INTO cache_entries
                (cache_key, source_key, files, include_dirs, defines, mtime,
                 ast_json, netlist_json, graph_data, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                cache_key, source_key,
                json.dumps(sorted(files)), json.dumps(sorted(include_dirs or [])),
                json.dumps(defines or {}, sort_keys=True),
                mtime, ast_json, netlist_json, graph_data, created_at
            ))
            conn.commit()
        finally:
            conn.close()

        return cache_key

    # ── 缓存删除 ───────────────────────────────────────────────────────────

    @classmethod
    def _delete_entry(cls, cache_key: str):
        conn = cls._get_db()
        try:
            conn.execute('DELETE FROM cache_entries WHERE cache_key = ?', (cache_key,))
            conn.commit()
        finally:
            conn.close()

    @classmethod
    def clear_cache(cls, file_pattern: Optional[str] = None) -> int:
        """
        清除缓存

        Args:
            file_pattern: 如果指定, 只删除涉及该文件的缓存
        """
        conn = cls._get_db()
        try:
            if file_pattern:
                # 删除涉及该文件的条目
                like_pattern = f'%{file_pattern}%'
                conn.execute(
                    'DELETE FROM cache_entries WHERE files LIKE ?',
                    (like_pattern,)
                )
            else:
                conn.execute('DELETE FROM cache_entries')
            count = conn.total_changes
            conn.commit()
            return count
        finally:
            conn.close()

    @classmethod
    def copy_to_cache(cls, ast_json: str, netlist_json: str) -> str:
        """
        将 JSON 文件复制到持久化缓存目录

        Returns:
            缓存目录路径
        """
        import uuid, shutil
        cls._ensure_dirs()
        cache_subdir = os.path.join(cls._cache_dir, 'jsons', uuid.uuid4().hex[:8])
        os.makedirs(cache_subdir, exist_ok=True)

        dest_ast = os.path.join(cache_subdir, 'ast.json')
        dest_netlist = os.path.join(cache_subdir, 'netlist.json')

        if os.path.exists(ast_json):
            shutil.copy2(ast_json, dest_ast)
        if os.path.exists(netlist_json):
            shutil.copy2(netlist_json, dest_netlist)

        return cache_subdir

    @classmethod
    def cache_stats(cls) -> Dict[str, Any]:
        """返回缓存统计"""
        cls._ensure_dirs()
        if not os.path.exists(cls._db_path):
            return {'entries': 0, 'size_bytes': 0, 'cache_dir': cls._cache_dir}

        conn = cls._get_db()
        try:
            row = conn.execute(
                'SELECT COUNT(*), SUM(LENGTH(graph_data)) FROM cache_entries'
            ).fetchone()
            return {
                'entries': row[0] or 0,
                'size_bytes': row[1] or 0,
                'cache_dir': cls._cache_dir,
                'db_path': cls._db_path,
            }
        finally:
            conn.close()

    # ── 缓存过期清理 ───────────────────────────────────────────────────────

    @classmethod
    def sweep(cls, max_age_days: float = 7) -> int:
        """删除超过 max_age_days 的缓存条目"""
        import time
        cutoff = time.time() - max_age_days * 86400
        conn = cls._get_db()
        try:
            conn.execute('DELETE FROM cache_entries WHERE created_at < ?', (cutoff,))
            count = conn.total_changes
            conn.commit()
            return count
        finally:
            conn.close()