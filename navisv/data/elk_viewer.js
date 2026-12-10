/* elk_viewer.js — navisv × elkjs 交互式渲染器
 *
 * 用法: 由 elk_html_template.py 嵌入到生成的 HTML 中。
 * 输入: GRAPH_DATA (navisv ElkExporter 输出的 elkjs JSON)
 * 输出: 渲染到 #graph 容器的 SVG,带颜色/箭头/端口
 *
 * 设计目标:
 *   Stage 2: ELK.layout() → SVG, 端口对齐, 颜色按 properties
 *            节点/边可点击 (info 面板在 <div id="info"> 显示)
 *            简单的 CSS hover 高亮
 *   Stage 4: 搜索框 (按名字过滤节点)
 *            节点类型过滤器 (Port/State/Operator/Literal 复选框)
 *            CDC toggle (高亮/隐藏跨时钟域边)
 */

(function () {
  'use strict';

  // ---------------------------------------------------------------------
  // Utility: 找节点或端口 (elkjs 把 source/target 拆到节点或子端口)
  // ---------------------------------------------------------------------
  function findEndpoint(layouted, id) {
    for (const c of layouted.children) {
      if (c.id === id) return { node: c, port: null };
      if (c.ports) {
        for (const p of c.ports) {
          if (p.id === id) return { node: c, port: p };
        }
      }
    }
    return null;
  }

  function endpointXY(endpoint, offX, offY) {
    if (!endpoint) return null;
    const { node, port } = endpoint;
    if (port) {
      return {
        x: node.x + port.x + port.width / 2 + offX,
        y: node.y + port.y + port.height / 2 + offY,
      };
    }
    return {
      x: node.x + node.width / 2 + offX,
      y: node.y + node.height / 2 + offY,
    };
  }

  // ---------------------------------------------------------------------
  // 主渲染函数
  // ---------------------------------------------------------------------
  function render(graphData) {
    return ELK.layout(graphData).then(function (layouted) {
      const w = Math.max(layouted.width || 600, 600);
      const h = Math.max(layouted.height || 400, 400);
      const off = 20;

      // (Stage 13) emoji 映射: 节点类型 + emoji 前缀
      // - Port (in/out): 📡 信号天线
      // - State (reg):   📦 仓库/容器
      // - Operator:      ⚙️ 齿轮 (if/<= 逻辑)
      // - Literal:       🔢 数字
      const KIND_EMOJI = {
        'Port': '📡',
        'State': '📦',
        'Operator': '⚙️',
        'Literal': '🔢',
      };

      let svg =
        '<svg width="' + (w + off * 2) + '" height="' + (h + off * 2) +
        '" xmlns="http://www.w3.org/2000/svg" id="graph-svg">';

      // arrow marker
      svg +=
        '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5"' +
        ' markerWidth="6" markerHeight="6" orient="auto">' +
        '<path d="M 0 0 L 10 5 L 0 10 z" fill="#2c3e50"/></marker></defs>';

      // (Stage 7) pan/zoom transform group — all content is inside this group
      svg += '<g id="graph-view" transform="translate(0,0) scale(1)">';

      // 边
      (layouted.edges || []).forEach(function (edge) {
        const s = findEndpoint(layouted, edge.sources[0]);
        const t = findEndpoint(layouted, edge.targets[0]);
        const sp = endpointXY(s, off, off);
        const tp = endpointXY(t, off, off);
        if (!sp || !tp) return;
        const color =
          (edge.properties && edge.properties.color) || '#2c3e50';
        const lbl =
          edge.labels && edge.labels[0] ? edge.labels[0].text : '';
        // (P2-1) 跨模块边画虚线，与 DOT/Mermaid 的 dashed 语义一致
        const isCross = !!(edge.properties && edge.properties.cross_module);
        const dash = isCross ? ' stroke-dasharray="6,3"' : '';
        svg +=
          '<line class="edge' + (isCross ? ' cross-module' : '') + '" x1="' + sp.x + '" y1="' + sp.y +
          '" x2="' + tp.x + '" y2="' + tp.y +
          '" stroke="' + color + '" stroke-width="1.8" marker-end="url(#arr)"' +
          dash +
          ' data-edge-id="' + edge.id + '"/>';
        if (lbl) {
          const mx = (sp.x + tp.x) / 2;
          const my = (sp.y + tp.y) / 2;
          svg +=
            '<text class="edge-label" x="' + mx + '" y="' + (my - 4) +
            '" text-anchor="middle">' + escapeHtml(lbl) + '</text>';
        }
      });

      // 节点
      (layouted.children || []).forEach(function (node) {
        const x = node.x + off;
        const y = node.y + off;
        const color =
          (node.properties && node.properties.color) || '#34495e';
        const kind = (node.properties && node.properties.kind) || '';
        const lbl =
          node.labels && node.labels[0] ? node.labels[0].text : node.id;
        const isOperator = (kind === 'Operator');
        const isLiteral = (kind === 'Literal');
        // (Stage C) uncertain 节点: location/timing/direction 不全 → 虚线/灰色提示
        const isUncertain = !!(node.properties && node.properties.uncertain);
        const confidence = (node.properties && node.properties.confidence) || 1.0;

        svg += '<g class="node node-' + kind.toLowerCase() +
               (isUncertain ? ' node-uncertain' : '') +
               '" data-node-id="' + node.id + '"' +
               (isUncertain ? ' title="⚠️ Uncertain (confidence: ' + confidence + ') — location/timing/direction 信息不全"' : '') +
               '>';

        if (isOperator) {
          // 菱形: 中心点 (x+w/2, y+h/2),四个角点
          const cx = x + node.width / 2;
          const cy = y + node.height / 2;
          const pts = [
            [cx, y],               // top
            [x + node.width, cy],  // right
            [cx, y + node.height], // bottom
            [x, cy]                // left
          ].map(function (p) { return p.join(','); }).join(' ');
          // (Stage 13) emoji 前缀
          const emojiPrefix = KIND_EMOJI['Operator'] ? KIND_EMOJI['Operator'] + ' ' : '';
          svg +=
            '<polygon class="node-shape operator" points="' + pts +
            '" fill="white" stroke="' + color + '" stroke-width="2"/>' +
            '<text class="node-label" x="' + cx + '" y="' + (cy + 4) +
            '">' + emojiPrefix + escapeHtml(lbl) + '</text>';
        } else if (isLiteral) {
          // 小矩形,颜色淡
          const emojiPrefix = KIND_EMOJI['Literal'] ? KIND_EMOJI['Literal'] + ' ' : '';
          svg +=
            '<rect class="node-shape literal" x="' + x + '" y="' + y +
            '" width="' + node.width + '" height="' + node.height +
            '" rx="4" fill="#ecf0f1" stroke="' + color +
            '" stroke-width="1.5" stroke-dasharray="3,2"/>' +
            '<text class="node-label literal" x="' + (x + node.width / 2) +
            '" y="' + (y + node.height / 2 + 4) + '">' +
            emojiPrefix + escapeHtml(lbl) + '</text>';
        } else {
          // (Stage 13) Port 或 State: 用 kind emoji 前缀
          const emojiPrefix = KIND_EMOJI[kind] ? KIND_EMOJI[kind] + ' ' : '';
          svg +=
            '<rect class="node-rect" x="' + x + '" y="' + y +
            '" width="' + node.width + '" height="' + node.height +
            '" rx="6" fill="white" stroke="' + color + '" stroke-width="2"/>' +
            '<text class="node-label" x="' + (x + node.width / 2) +
            '" y="' + (y + node.height / 2 + 4) + '">' +
            emojiPrefix + escapeHtml(lbl) + '</text>';
        }
        if (node.ports) {
          node.ports.forEach(function (port) {
            const side =
              (port.layoutOptions &&
                port.layoutOptions.portConstraints &&
                port.layoutOptions.portConstraints.fixedSide) ||
              'WEST';
            let px, py;
            if (side === 'WEST') {
              px = x;
              py = y + node.height / 2;
            } else {
              px = x + node.width;
              py = y + node.height / 2;
            }
            svg +=
              '<circle class="port" cx="' + px + '" cy="' + py +
              '" r="3.5" fill="white" stroke="' + color +
              '" stroke-width="2"/>';
          });
        }
        svg += '</g>';
      });

      // Legend (固定右上角) - 包含 Operator / Literal (Stage 2.5)
      // (Stage 13) 加 emoji 到 legend
      svg += '<g class="legend" transform="translate(' + (off + 10) + ',' + (off + 10) + ')">';
      svg +=
        '<rect x="0" y="0" width="190" height="134" fill="white"' +
        ' stroke="#bdc3c7" rx="4" opacity="0.95"/>';
      svg += '<text class="legend-title" x="10" y="18">Legend</text>';
      // State
      svg +=
        '<rect x="10" y="28" width="14" height="10" fill="white"' +
        ' stroke="#27ae60" stroke-width="2"/>' +
        '<text class="legend-text" x="30" y="37">📦 State (Reg)</text>';
      // Port
      svg +=
        '<rect x="10" y="44" width="14" height="10" fill="white"' +
        ' stroke="#3498db" stroke-width="2"/>' +
        '<text class="legend-text" x="30" y="53">📡 Port (in/out)</text>';
      // Operator (菱形)
      svg +=
        '<polygon points="10,72 17,64 24,72 17,80" fill="white"' +
        ' stroke="#e67e22" stroke-width="2"/>' +
        '<text class="legend-text" x="30" y="72">⚙️ Operator (if/&lt;=)</text>';
      // Literal (虚线)
      svg +=
        '<rect x="10" y="88" width="14" height="10" fill="#ecf0f1"' +
        ' stroke="#7f8c8d" stroke-width="1.5" stroke-dasharray="2,2"/>' +
        '<text class="legend-text" x="30" y="97">🔢 Literal (4&#39;h1)</text>';
      // AlwaysFF (边)
      svg +=
        '<line x1="10" y1="108" x2="24" y2="108" stroke="#16a085"' +
        ' stroke-width="2"/>' +
        '<text class="legend-text" x="30" y="111">AlwaysFF</text>';
      // (P2-1) 跨模块边（虚线）
      svg +=
        '<line x1="10" y1="124" x2="24" y2="124" stroke="#7f8c8d"' +
        ' stroke-width="2" stroke-dasharray="6,3"/>' +
        '<text class="legend-text" x="30" y="127">跨模块 (dashed)</text>';
      svg += '</g>';

      svg += '</g>';  // close #graph-view
      svg += '</svg>';

      const container = document.getElementById('graph');
      if (container) container.innerHTML = svg;

      // 点击交互: 节点 / 边 → 显示到 #info
      setupClickHandlers(layouted);

      // (Stage 7) pan/zoom 交互
      setupPanZoom();

      // (Stage 10) 导出菜单 (只需要绑一次)
      bindExportMenu();

      // (Stage 12) 键盘快捷键
      bindKeyboardShortcuts();

      // (Stage 16) 主题切换
      bindThemeSelect();

      // (Stage 18) 分享 URL: 从 hash 恢复状态 + 监听变化
      bindShareUrl();

      // (Stage 20) 右键菜单
      bindContextMenu();
    });
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  }

  // ---------------------------------------------------------------------
  // (Stage 7) Pan / Zoom
  //  - wheel 滚轮: 以鼠标位置为原点缩放
  //  - drag 背景: 平移 (节点/边 不触发, 用 target 检测)
  //  - 工具栏按钮: zoom-in / zoom-out / reset
  //  - 显示当前 zoom % 在 #zoom-level
  // ---------------------------------------------------------------------
  let viewState = { scale: 1, tx: 0, ty: 0 };
  let isPanning = false;
  let panStart = { x: 0, y: 0, tx: 0, ty: 0 };

  function applyViewTransform() {
    const g = document.getElementById('graph-view');
    if (!g) return;
    g.setAttribute(
      'transform',
      'translate(' + viewState.tx + ',' + viewState.ty + ') ' +
      'scale(' + viewState.scale + ')'
    );
    const zl = document.getElementById('zoom-level');
    if (zl) zl.textContent = Math.round(viewState.scale * 100) + '%';
    // (Stage 22) minimap viewport 同步 pan/zoom
    if (typeof updateMiniMapViewport === 'function') {
      try { updateMiniMapViewport(); } catch (e) { /* minimap not ready */ }
    }
  }

  function clampScale(s) {
    return Math.max(0.1, Math.min(5, s));
  }

  function zoomAt(factor, cx, cy) {
    const newScale = clampScale(viewState.scale * factor);
    const actualFactor = newScale / viewState.scale;
    // 保持缩放原点 (cx, cy) 不动
    viewState.tx = cx - (cx - viewState.tx) * actualFactor;
    viewState.ty = cy - (cy - viewState.ty) * actualFactor;
    viewState.scale = newScale;
    applyViewTransform();
  }

  function resetView() {
    viewState = { scale: 1, tx: 0, ty: 0 };
    applyViewTransform();
  }

  // ---------------------------------------------------------------------
  // (Stage 10) Export menu — 下载 SVG / PNG / JSON / Mermaid
  //  - client-side blob 下载 (不需 server)
  //  - PNG 用 canvas + Image 从 SVG 渲染
  //  - Mermaid 用 flowchart LR 语法生成
  // ---------------------------------------------------------------------

  function downloadBlob(filename, mimeType, content) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  function downloadSvg() {
    const svg = document.getElementById('graph-svg');
    if (!svg) return;
    // 克隆 SVG (避免修改 DOM)
    const clone = svg.cloneNode(true);
    // 加 XML namespace (下载后独立可用)
    clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    // 加白色背景 (svg 默认透明)
    const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
    rect.setAttribute('width', '100%');
    rect.setAttribute('height', '100%');
    rect.setAttribute('fill', 'white');
    clone.insertBefore(rect, clone.firstChild);
    const xml = new XMLSerializer().serializeToString(clone);
    downloadBlob('navisv_elk.svg', 'image/svg+xml;charset=utf-8', xml);
  }

  function downloadPng() {
    const svg = document.getElementById('graph-svg');
    if (!svg) return;
    // 克隆 + 序列化
    const clone = svg.cloneNode(true);
    clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
    rect.setAttribute('width', '100%');
    rect.setAttribute('height', '100%');
    rect.setAttribute('fill', 'white');
    clone.insertBefore(rect, clone.firstChild);
    const xml = new XMLSerializer().serializeToString(clone);
    const blob = new Blob([xml], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const img = new Image();
    img.onload = function () {
      const canvas = document.createElement('canvas');
      const scale = 2;  // 2x 高清
      canvas.width = (svg.getAttribute('width') || 800) * scale;
      canvas.height = (svg.getAttribute('height') || 600) * scale;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = 'white';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      canvas.toBlob(function (pngBlob) {
        if (!pngBlob) return;
        const pngUrl = URL.createObjectURL(pngBlob);
        const a = document.createElement('a');
        a.href = pngUrl;
        a.download = 'navisv_elk.png';
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        setTimeout(function () { URL.revokeObjectURL(pngUrl); URL.revokeObjectURL(url); }, 1000);
      }, 'image/png');
    };
    img.onerror = function () {
      URL.revokeObjectURL(url);
      console.error('PNG export: failed to load SVG into Image');
    };
    img.src = url;
  }

  function downloadJson() {
    if (!currentLayouted) return;
    const json = JSON.stringify(currentLayouted, null, 2);
    downloadBlob('navisv_elk.json', 'application/json;charset=utf-8', json);
  }

  // Mermaid flowchart LR 生成
  // - 节点 ID 清理 (mermaid 要求 ID 是 [A-Za-z0-9_])
  // - 端口引用 (e.g., "node.port") 简化为 node
  // - 边: A --> B
  function sanitizeMermaidId(id) {
    return String(id).replace(/[^A-Za-z0-9_]/g, '_');
  }

  function mermaidIdMap(layouted) {
    const map = {};
    let idx = 0;
    (layouted.children || []).forEach(function (c) {
      const safe = sanitizeMermaidId(c.id);
      map[c.id] = 'n' + (idx++) + '_' + safe;
    });
    return map;
  }

  function generateMermaid() {
    if (!currentLayouted) return '';
    const idMap = mermaidIdMap(currentLayouted);
    const lines = ['flowchart LR'];
    // 节点定义
    (currentLayouted.children || []).forEach(function (c) {
      const label = getNodeLabel(c).replace(/"/g, '\\"').replace(/\n/g, ' ');
      lines.push('  ' + idMap[c.id] + '["' + label + '"]');
    });
    // 边
    (currentLayouted.edges || []).forEach(function (e) {
      const src = e.sources && e.sources[0];
      const tgt = e.targets && e.targets[0];
      if (!src || !tgt || !idMap[src] || !idMap[tgt]) return;
      // 提取端口 id (e.g., "node.port" → node)
      const srcNode = src.split('.')[0];
      const tgtNode = tgt.split('.')[0];
      if (!idMap[srcNode] || !idMap[tgtNode]) return;
      const lbl = e.labels && e.labels[0] ? e.labels[0].text : '';
      const isCdc = e.properties && e.properties.cdc;
      const isCross = e.properties && e.properties.cross_module;
      // (P2-1) 跨模块边用虚线 -.->，与 DOT/Mermaid 导出一致
      const arrow = isCross ? '-.->' : (isCdc ? '==>' : '-->');
      const comment = lbl ? '|' + lbl.replace(/\|/g, '/') + '|' : '';
      lines.push('  ' + idMap[srcNode] + ' ' + arrow + comment + ' ' + idMap[tgtNode]);
    });
    return lines.join('\n') + '\n';
  }

  function downloadMermaid() {
    const code = generateMermaid();
    if (!code) return;
    downloadBlob('navisv_elk.mmd', 'text/plain;charset=utf-8', code);
  }

  function bindExportMenu() {
    const btn = document.getElementById('export-btn');
    const menu = document.getElementById('export-menu');
    if (!btn || !menu) return;
    // 点击按钮 → toggle menu
    btn.addEventListener('click', function (e) {
      e.stopPropagation();
      const hidden = menu.hasAttribute('hidden');
      if (hidden) menu.removeAttribute('hidden');
      else menu.setAttribute('hidden', '');
      btn.classList.toggle('active', !hidden);
    });
    // 点击 menu item
    menu.querySelectorAll('.export-item').forEach(function (item) {
      item.addEventListener('click', function () {
        const fmt = item.dataset.format;
        if (fmt === 'svg') downloadSvg();
        else if (fmt === 'png') downloadPng();
        else if (fmt === 'json') downloadJson();
        else if (fmt === 'mermaid') downloadMermaid();
        // 关闭 menu
        menu.setAttribute('hidden', '');
        btn.classList.remove('active');
      });
    });
    // 点击其他地方关闭 menu
    document.addEventListener('click', function (e) {
      if (!e.target.closest('#export-dropdown')) {
        menu.setAttribute('hidden', '');
        btn.classList.remove('active');
      }
    });
  }

  // ---------------------------------------------------------------------
  // (Stage 12) Keyboard shortcuts
  //  - Cmd+F / Ctrl+F → focus search (prevent browser find)
  //  - Esc → close sidebar / clear search / close help (优先级)
  //  - +/-/0 → zoom in/out/reset
  //  - C → toggle CDC
  //  - 1/2/3/4 → toggle port/state/operator/literal
  //  - ? / / → show help modal
  //  - 搜索 input 获得焦点时, 只允许 Esc
  // ---------------------------------------------------------------------

  function isTypingInSearch(target) {
    if (!target) return false;
    const tag = target.tagName;
    return tag === 'INPUT' || tag === 'TEXTAREA' || target.isContentEditable;
  }

  function openHelp() {
    const m = document.getElementById('help-modal');
    if (m) m.removeAttribute('hidden');
  }

  function closeHelp() {
    const m = document.getElementById('help-modal');
    if (m) m.setAttribute('hidden', '');
  }

  function isHelpOpen() {
    const m = document.getElementById('help-modal');
    return m && !m.hasAttribute('hidden');
  }

  function isSidebarOpen() {
    const s = document.getElementById('sidebar');
    return s && !s.classList.contains('sidebar-closed');
  }

  function closeSidebar() {
    const s = document.getElementById('sidebar');
    if (s) s.classList.add('sidebar-closed');
  }

  function focusSearch() {
    const s = document.getElementById('search-input');
    if (s) {
      s.focus();
      s.select && s.select();
    }
  }

  function clearSearch() {
    const s = document.getElementById('search-input');
    if (s && s.value) {
      s.value = '';
      applyFilters();
    }
  }

  function zoomIn() {
    zoomAt(1.25, window.innerWidth / 2, window.innerHeight / 2);
  }

  function zoomOut() {
    zoomAt(1 / 1.25, window.innerWidth / 2, window.innerHeight / 2);
  }

  function resetViewAction() {
    resetView();
  }

  function toggleCdc() {
    const btn = document.getElementById('toggle-cdc');
    if (btn) btn.click();
  }

  function toggleCheckbox(id) {
    const cb = document.getElementById(id);
    if (cb) {
      cb.checked = !cb.checked;
      applyFilters();
    }
  }

  function handleShortcut(e) {
    // Esc 总是处理 (包括 input 内)
    if (e.key === 'Escape') {
      if (isHelpOpen()) { closeHelp(); e.preventDefault(); return; }
      if (isSidebarOpen()) { closeSidebar(); e.preventDefault(); return; }
      // (Stage 23) Esc 优先级: 多选有内容 → 清空多选
      if (selectedNodes.size > 0) { clearSelection(); e.preventDefault(); return; }
      // 如果在 input 中, 清除搜索
      const s = document.getElementById('search-input');
      if (s && s.value) { clearSearch(); e.preventDefault(); }
      return;
    }

    // input/textarea 中跳过其他快捷键
    if (isTypingInSearch(e.target)) return;

    // Cmd/Ctrl+F → focus search
    if ((e.metaKey || e.ctrlKey) && (e.key === 'f' || e.key === 'F')) {
      e.preventDefault();
      focusSearch();
      return;
    }

    // 单字符快捷键
    if (e.metaKey || e.ctrlKey || e.altKey) return;

    switch (e.key) {
      case '+':
      case '=':
        e.preventDefault();
        zoomIn();
        break;
      case '-':
      case '_':
        e.preventDefault();
        zoomOut();
        break;
      case '0':
        e.preventDefault();
        resetViewAction();
        break;
      case 'c':
      case 'C':
        e.preventDefault();
        toggleCdc();
        break;
      case '1':
        e.preventDefault();
        toggleCheckbox('show-port');
        break;
      case '2':
        e.preventDefault();
        toggleCheckbox('show-state');
        break;
      case '3':
        e.preventDefault();
        toggleCheckbox('show-operator');
        break;
      case '4':
        e.preventDefault();
        toggleCheckbox('show-literal');
        break;
      case '?':
      case '/':
        e.preventDefault();
        openHelp();
        break;
    }
  }

  function bindKeyboardShortcuts() {
    document.addEventListener('keydown', handleShortcut);
    // close 按钮
    const closeBtn = document.getElementById('help-close');
    if (closeBtn) closeBtn.addEventListener('click', closeHelp);
    // 点击 modal overlay 关闭
    const modal = document.getElementById('help-modal');
    if (modal) {
      modal.addEventListener('click', function (e) {
        if (e.target === modal) closeHelp();
      });
    }
  }

  // ---------------------------------------------------------------------
  // (Stage 16) Theme switcher — Light / Dark / Auto
  //  - 用 :root[data-theme] 属性切换 CSS 变量
  //  - Auto 模式跟系统 prefers-color-scheme 同步
  //  - 选择持久化到 localStorage (跨页面刷新)
  // ---------------------------------------------------------------------

  const THEME_STORAGE_KEY = 'navisv_elk_theme';

  function getSystemTheme() {
    if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
      return 'dark';
    }
    return 'light';
  }

  function getSavedTheme() {
    try {
      return localStorage.getItem(THEME_STORAGE_KEY) || 'auto';
    } catch (e) {
      return 'auto';  // localStorage 可能被禁用 (隐私模式)
    }
  }

  function saveTheme(theme) {
    try {
      localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch (e) {
      // localStorage 写入失败, 静默忽略
    }
  }

  function applyTheme(theme) {
    const actual = theme === 'auto' ? getSystemTheme() : theme;
    document.documentElement.setAttribute('data-theme', actual);
    document.documentElement.setAttribute('data-theme-source', theme);
    // 同步 select 值
    const sel = document.getElementById('theme-select');
    if (sel && sel.value !== theme) sel.value = theme;
  }

  function bindThemeSelect() {
    const sel = document.getElementById('theme-select');
    if (!sel) return;
    // 初始值: 优先 localStorage, 否则 auto
    sel.value = getSavedTheme();
    sel.addEventListener('change', function () {
      const theme = sel.value;
      saveTheme(theme);
      applyTheme(theme);
    });
    // Auto 模式: 跟随系统变化
    if (window.matchMedia) {
      const mq = window.matchMedia('(prefers-color-scheme: dark)');
      const handler = function () {
        const current = getSavedTheme();
        if (current === 'auto') applyTheme('auto');
      };
      if (mq.addEventListener) mq.addEventListener('change', handler);
      else if (mq.addListener) mq.addListener(handler);  // 旧浏览器 fallback
    }
  }

  // ---------------------------------------------------------------------
  // (Stage 18) Share URL — encode viewer state to URL hash
  //  - search / filters / CDC / pan / zoom / theme → #key=val&key=val
  //  - 启动时 restoreFromHash() 恢复状态
  //  - 状态变化时 debounced updateHash() 写 location.hash
  //  - Share 按钮复制完整 URL 到 clipboard + toast 提示
  // ---------------------------------------------------------------------

  // 收集当前 UI 状态
  function getStateFromUI() {
    const search = (document.getElementById('search-input') || {}).value || '';
    const showPort = (document.getElementById('show-port') || {}).checked;
    const showState = (document.getElementById('show-state') || {}).checked;
    const showOperator = (document.getElementById('show-operator') || {}).checked;
    const showLiteral = (document.getElementById('show-literal') || {}).checked;
    const cdcOn = (document.getElementById('toggle-cdc') || {}).dataset.on === 'true';
    const themeSel = document.getElementById('theme-select');
    const theme = themeSel ? themeSel.value : 'auto';
    return {
      q: search,
      f: [
        showPort ? 'p' : '',
        showState ? 's' : '',
        showOperator ? 'o' : '',
        showLiteral ? 'l' : ''
      ].join(''),
      cdc: cdcOn ? '1' : '0',
      t: theme,
      v: viewState.scale.toFixed(2) + ',' + viewState.tx + ',' + viewState.ty,
    };
  }

  // 编码状态到 hash string
  function encodeState(state) {
    const parts = [];
    if (state.q) parts.push('q=' + encodeURIComponent(state.q));
    if (state.f) parts.push('f=' + state.f);
    if (state.cdc === '1') parts.push('cdc=1');
    if (state.t && state.t !== 'auto') parts.push('t=' + state.t);
    if (state.v && state.v !== '1.00,0,0') parts.push('v=' + state.v);
    return parts.join('&');
  }

  // 解码 hash string 到 state 对象
  function decodeState(hash) {
    const s = (hash || '').replace(/^#/, '');
    const state = {};
    if (!s) return state;
    s.split('&').forEach(function (kv) {
      const i = kv.indexOf('=');
      if (i < 0) return;
      const k = kv.substring(0, i);
      const v = decodeURIComponent(kv.substring(i + 1));
      state[k] = v;
    });
    return state;
  }

  // 把 state 应用到 UI
  function applyState(state) {
    if (state.q !== undefined) {
      const search = document.getElementById('search-input');
      if (search) search.value = state.q;
    }
    if (state.f !== undefined) {
      const f = state.f;
      const cbPort = document.getElementById('show-port');
      const cbState = document.getElementById('show-state');
      const cbOp = document.getElementById('show-operator');
      const cbLit = document.getElementById('show-literal');
      if (cbPort) cbPort.checked = f.indexOf('p') >= 0;
      if (cbState) cbState.checked = f.indexOf('s') >= 0;
      if (cbOp) cbOp.checked = f.indexOf('o') >= 0;
      if (cbLit) cbLit.checked = f.indexOf('l') >= 0;
    }
    if (state.cdc !== undefined) {
      const btn = document.getElementById('toggle-cdc');
      if (btn) {
        const on = state.cdc === '1';
        btn.dataset.on = on ? 'true' : 'false';
        btn.textContent = 'CDC: ' + (on ? 'on' : 'off');
        btn.classList.toggle('active', on);
      }
    }
    if (state.t !== undefined) {
      const sel = document.getElementById('theme-select');
      if (sel) {
        sel.value = state.t;
        saveTheme(state.t);
        applyTheme(state.t);
      }
    }
    if (state.v !== undefined) {
      const parts = state.v.split(',');
      if (parts.length === 3) {
        viewState.scale = parseFloat(parts[0]) || 1;
        viewState.tx = parseFloat(parts[1]) || 0;
        viewState.ty = parseFloat(parts[2]) || 0;
        applyViewTransform();
      }
    }
  }

  // debounce: 300ms 后写 hash (避免频繁 history)
  let hashUpdateTimer = null;
  function updateHash() {
    if (hashUpdateTimer) clearTimeout(hashUpdateTimer);
    hashUpdateTimer = setTimeout(function () {
      const state = getStateFromUI();
      const encoded = encodeState(state);
      const newHash = encoded ? '#' + encoded : '';
      if (location.hash !== newHash) {
        // 用 replaceState 避免污染历史栈
        try {
          history.replaceState(null, '', newHash || location.pathname + location.search);
        } catch (e) {
          location.hash = newHash;
        }
      }
    }, 300);
  }

  function restoreFromHash() {
    const state = decodeState(location.hash);
    applyState(state);
  }

  function copyShareUrl() {
    const url = location.href;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(showToast).catch(fallbackCopy);
    } else {
      fallbackCopy();
    }
    function fallbackCopy() {
      const ta = document.createElement('textarea');
      ta.value = url;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand('copy'); showToast(); } catch (e) { /* ignore */ }
      document.body.removeChild(ta);
    }
  }

  function showToast() {
    const toast = document.getElementById('toast');
    if (!toast) return;
    toast.classList.add('toast-show');
    setTimeout(function () { toast.classList.remove('toast-show'); }, 1500);
  }

  function bindShareUrl() {
    // 启动恢复
    restoreFromHash();
    // 监听状态变化, debounced 写 hash
    const search = document.getElementById('search-input');
    if (search) search.addEventListener('input', updateHash);
    ['show-port', 'show-state', 'show-operator', 'show-literal'].forEach(function (id) {
      const cb = document.getElementById(id);
      if (cb) cb.addEventListener('change', updateHash);
    });
    const cdcBtn = document.getElementById('toggle-cdc');
    if (cdcBtn) cdcBtn.addEventListener('click', updateHash);
    const themeSel = document.getElementById('theme-select');
    if (themeSel) themeSel.addEventListener('change', updateHash);
    // pan/zoom (用我们现有的 zoomAt 函数已经更新 viewState, 需要在变换后调用 updateHash)
    // 简单处理: 用 setInterval 检查 viewState 是否变化 (100ms)
    let lastV = '';
    setInterval(function () {
      const v = viewState.scale.toFixed(2) + ',' + viewState.tx + ',' + viewState.ty;
      if (v !== lastV) {
        lastV = v;
        updateHash();
      }
    }, 300);
    // Share 按钮
    const shareBtn = document.getElementById('share-url');
    if (shareBtn) shareBtn.addEventListener('click', copyShareUrl);
  }

  // ---------------------------------------------------------------------
  // (Stage 20) 右键菜单 — 节点/边 context menu
  //  - 6 个 actions: highlight / hide / copy-name / view-source /
  //    filter-incoming / filter-outgoing
  //  - 隐藏浏览器默认菜单 (preventDefault)
  //  - 点击外部 / Esc 关闭
  //  - copy-name 用 navigator.clipboard + textarea fallback
  // ---------------------------------------------------------------------

  let contextTarget = null;  // 当前右键点击的节点或边

  function showContextMenu(x, y, target, kind) {
    const menu = document.getElementById('context-menu');
    if (!menu) return;
    contextTarget = { el: target, kind: kind };
    // 定位: 不超出窗口
    menu.style.left = Math.min(x, window.innerWidth - 200) + 'px';
    menu.style.top = Math.min(y, window.innerHeight - 220) + 'px';
    menu.removeAttribute('hidden');
  }

  function closeContextMenu() {
    const menu = document.getElementById('context-menu');
    if (menu) menu.setAttribute('hidden', '');
    contextTarget = null;
  }

  function isContextMenuOpen() {
    const m = document.getElementById('context-menu');
    return m && !m.hasAttribute('hidden');
  }

  function copyToClipboard(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).catch(function () {
        return Promise.resolve(fallbackCopyText(text));
      });
    }
    return Promise.resolve(fallbackCopyText(text));
  }

  function fallbackCopyText(text) {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); } catch (e) { /* ignore */ }
    document.body.removeChild(ta);
  }

  function doContextAction(action) {
    if (!contextTarget) return;
    const id = contextTarget.el.dataset.nodeId || contextTarget.el.dataset.edgeId;
    const isNode = !!contextTarget.el.dataset.nodeId;
    let node = null, edge = null;
    if (isNode) {
      node = (currentLayouted.children || []).find(function (c) { return c.id === id; });
    } else {
      edge = (currentLayouted.edges || []).find(function (e) { return e.id === id; });
    }

    switch (action) {
      case 'highlight':
        if (isNode && node) {
          contextTarget.el.classList.add('highlighted');
        }
        showToastHighlight();
        break;
      case 'hide':
        if (isNode && node) {
          contextTarget.el.classList.add('hidden');
        }
        break;
      case 'copy-name':
        if (isNode && node) {
          copyToClipboard(getNodeLabel(node));
          showToast();
        }
        break;
      case 'view-source': {
        const p = isNode ? (node && node.properties) : (edge && edge.properties);
        if (p && p.file && p.file !== 'N/A') {
          const srcLink = buildSourceLink(p.file, p.line);
          if (srcLink) window.open(srcLink, '_blank', 'noopener');
        }
        break;
      }
      case 'filter-incoming':
      case 'filter-outgoing':
        if (isNode && node) {
          const search = document.getElementById('search-input');
          if (search) {
            search.value = getNodeLabel(node);
            applyFilters();
          }
        }
        break;
    }
    closeContextMenu();
  }

  function showToastHighlight() {
    const toast = document.getElementById('toast');
    if (!toast) return;
    toast.textContent = '⭐ Highlighted';
    toast.classList.add('toast-show');
    setTimeout(function () {
      toast.textContent = '✅ URL copied to clipboard';
      toast.classList.remove('toast-show');
    }, 1500);
  }

  function bindContextMenu() {
    const svg = document.getElementById('graph-svg');
    if (!svg) return;
    // 节点/边右键
    svg.addEventListener('contextmenu', function (e) {
      const node = e.target.closest('.node');
      const edge = e.target.closest('.edge');
      if (node || edge) {
        e.preventDefault();
        const target = node || edge;
        const kind = node ? 'node' : 'edge';
        showContextMenu(e.clientX, e.clientY, target, kind);
      }
    });
    // 点击菜单项
    const menu = document.getElementById('context-menu');
    if (menu) {
      menu.querySelectorAll('.ctx-item').forEach(function (item) {
        item.addEventListener('click', function () {
          doContextAction(item.dataset.action);
        });
      });
    }
    // 点击其他位置关闭
    document.addEventListener('click', function (e) {
      if (isContextMenuOpen() && !e.target.closest('#context-menu')) {
        closeContextMenu();
      }
    });
    // Esc 关闭
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && isContextMenuOpen()) {
        closeContextMenu();
        e.preventDefault();
      }
    });
  }

  function setupPanZoom() {
    const svg = document.getElementById('graph-svg');
    if (!svg) return;

    // wheel 缩放 (用 ctrlKey 修饰避免和浏览器原生冲突, 但这里直接拦截)
    svg.addEventListener('wheel', function (e) {
      e.preventDefault();
      const rect = svg.getBoundingClientRect();
      const cx = e.clientX - rect.left;
      const cy = e.clientY - rect.top;
      const factor = e.deltaY < 0 ? 1.15 : 1 / 1.15;
      zoomAt(factor, cx, cy);
    }, { passive: false });

    // drag pan — 鼠标按下在 SVG 背景时触发 (不在节点/边)
    svg.addEventListener('mousedown', function (e) {
      // 只在背景 (svg 本身) 触发; 节点/边 会阻止 mousedown
      if (e.target.closest('.node, .edge, .port, .legend')) return;
      isPanning = true;
      panStart = { x: e.clientX, y: e.clientY, tx: viewState.tx, ty: viewState.ty };
      svg.classList.add('panning');
      e.preventDefault();
    });

    window.addEventListener('mousemove', function (e) {
      if (!isPanning) return;
      viewState.tx = panStart.tx + (e.clientX - panStart.x);
      viewState.ty = panStart.ty + (e.clientY - panStart.y);
      applyViewTransform();
    });

    window.addEventListener('mouseup', function () {
      if (isPanning) {
        isPanning = false;
        svg.classList.remove('panning');
      }
    });

    // 工具栏按钮
    const zoomIn = document.getElementById('zoom-in');
    if (zoomIn) zoomIn.addEventListener('click', function () {
      const rect = svg.getBoundingClientRect();
      zoomAt(1.25, rect.width / 2, rect.height / 2);
    });
    const zoomOut = document.getElementById('zoom-out');
    if (zoomOut) zoomOut.addEventListener('click', function () {
      const rect = svg.getBoundingClientRect();
      zoomAt(1 / 1.25, rect.width / 2, rect.height / 2);
    });
    const reset = document.getElementById('reset-view');
    if (reset) reset.addEventListener('click', resetView);

    // 初始同步 zoom-level 显示
    applyViewTransform();
  }

  function setupClickHandlers(layouted) {
    const info = document.getElementById('info');
    if (!info) return;

    document.querySelectorAll('.node').forEach(function (g) {
      g.addEventListener('click', function (e) {
        const id = g.dataset.nodeId;
        const node = (layouted.children || []).find(function (c) {
          return c.id === id;
        });
        if (!node) return;
        // (Stage 23) Shift+click → 多选添加; 普通 click → 单选
        if (e.shiftKey) {
          if (selectedNodes.has(id)) {
            selectedNodes.delete(id);
            g.classList.remove('selected');
          } else {
            selectedNodes.add(id);
            g.classList.add('selected');
          }
        } else {
          // 普通 click: 清旧 + 选这个
          clearSelection();
          selectedNodes.add(id);
          g.classList.add('selected');
        }
        const p = node.properties || {};
        // (Stage 9) 节点详情侧边栏 — 替换 #info 文本式展示
        const sidebar = document.getElementById('sidebar');
        const sidebarBody = document.getElementById('sidebar-body');
        const sidebarTitle = document.getElementById('sidebar-title');
        if (sidebar && sidebarBody && sidebarTitle) {
          renderNodeDetails(node, layouted, sidebarBody, sidebarTitle);
          renderMultiSelectBanner(sidebarBody, sidebarTitle);
          sidebar.classList.remove('sidebar-closed');
        } else {
          // 后备: 底部 #info 文本
          info.textContent =
            'Node: ' + id + '\n' +
            'Kind: ' + (p.kind || 'N/A') + '\n' +
            'Direction: ' + (p.direction || 'N/A') + '\n' +
            'Module: ' + (p.module || 'N/A') + '\n' +
            'File: ' + (p.file || 'N/A') + '\n' +
            'Line: ' + (p.line || 'N/A') + '\n' +
            'Timing: ' + (p.timing || 'N/A');
        }
      });
    });

    document.querySelectorAll('.edge').forEach(function (line) {
      line.addEventListener('click', function () {
        const id = line.dataset.edgeId;
        const edge = (layouted.edges || []).find(function (e) {
          return e.id === id;
        });
        if (!edge) return;
        const p = edge.properties || {};
        // (Stage 9) 边详情侧边栏
        const sidebar = document.getElementById('sidebar');
        const sidebarBody = document.getElementById('sidebar-body');
        const sidebarTitle = document.getElementById('sidebar-title');
        if (sidebar && sidebarBody && sidebarTitle) {
          renderEdgeDetails(edge, layouted, sidebarBody, sidebarTitle);
          sidebar.classList.remove('sidebar-closed');
        } else {
          info.textContent =
            'Edge: ' + id + '\n' +
            'Timing: ' + (p.timing || 'N/A') + '\n' +
            'Edge kind: ' + (p.edge_kind || 'N/A') + '\n' +
            'Condition: ' + (p.condition || '(none)') + '\n' +
            'Condition kind: ' + (p.condition_kind || 'N/A') + '\n' +
            'Control signals: ' +
            ((p.condition_signals || []).join(', ') || '(none)') + '\n' +
            'CDC: ' + (p.cdc ? 'YES' : 'no') + '\n' +
            'Cross-module: ' + (p.cross_module ? 'YES (跨模块)' : 'no') + '\n' +
            'Path count: ' + (p.path_count || 1);
        }
      });
    });

    // (Stage 9) 侧边栏关闭按钮
    const closeBtn = document.getElementById('sidebar-close');
    if (closeBtn) {
      closeBtn.addEventListener('click', function () {
        const sb = document.getElementById('sidebar');
        if (sb) sb.classList.add('sidebar-closed');
      });
    }
  }

  // ---------------------------------------------------------------------
  // (Stage 9) Sidebar rendering
  // ---------------------------------------------------------------------

  // 辅助: 转义 HTML (防 XSS)
  function escHtml(s) {
    return escapeHtml(String(s));
  }

  // 辅助: 找节点label (elkjs 把 text 放在 labels[0].text)
  function getNodeLabel(node) {
    return (node.labels && node.labels[0] && node.labels[0].text) || node.id || '';
  }

  // 辅助: 节点入边 (target == nodeId)
  function getIncomingEdges(nodeId, layouted) {
    return (layouted.edges || []).filter(function (e) {
      return e.targets && e.targets.indexOf(nodeId) >= 0;
    });
  }

  // 辅助: 节点出边 (sources[0] == nodeId)
  function getOutgoingEdges(nodeId, layouted) {
    return (layouted.edges || []).filter(function (e) {
      return e.sources && e.sources.indexOf(nodeId) >= 0;
    });
  }

  // 辅助: 从 source/target ID 找节点 label
  function labelForEndpoint(endpointId, layouted) {
    for (const c of (layouted.children || [])) {
      if (c.id === endpointId) return getNodeLabel(c);
    }
    return endpointId;  // fallback
  }

  // 跳转源码: file:// + path + #Lline
  function buildSourceLink(file, line) {
    if (!file || file === 'N/A') return null;
    // 简单 URL encode
    const encoded = file.split('/').map(encodeURIComponent).join('/');
    return 'file://' + encoded + (line ? '#L' + line : '');
  }

  // 渲染节点详情 (侧边栏主体)
  function renderNodeDetails(node, layouted, sidebarBody, sidebarTitle) {
    const p = node.properties || {};
    const id = node.id || '';
    const label = getNodeLabel(node);
    const kind = p.kind || 'N/A';
    const incoming = getIncomingEdges(id, layouted);
    const outgoing = getOutgoingEdges(id, layouted);

    // 标题
    sidebarTitle.textContent = (kind !== 'N/A' ? kind + ': ' : '') + label;

    let html = '';
    // 基本信息 (key-value table)
    html += '<table class="sidebar-props">';
    html += propRow('ID', id);
    html += propRow('Kind', kind);
    html += propRow('Direction', p.direction || 'N/A');
    html += propRow('Module', p.module || 'N/A');
    html += propRow('Width', p.width || 'N/A');
    html += propRow('Timing', p.timing || 'N/A');
    if (p.file && p.file !== 'N/A') {
      const srcLink = buildSourceLink(p.file, p.line);
      html += propRowHtml('Location',
        '<span class="loc-file">' + escHtml(p.file) + '</span>' +
        (p.line ? '<span class="loc-line">:' + escHtml(p.line) + '</span>' : '') +
        (srcLink ? ' <a class="source-link" href="' + srcLink +
          '" target="_blank" rel="noopener">view source ↗</a>' : ''));
    } else {
      html += propRow('File', 'N/A');
    }
    html += '</table>';

    // 入边列表
    html += '<h3 class="sidebar-section">Incoming (' + incoming.length + ')</h3>';
    if (incoming.length === 0) {
      html += '<p class="sidebar-empty-mini">No incoming edges.</p>';
    } else {
      html += '<ul class="edge-list">';
      incoming.slice(0, 20).forEach(function (e) {
        const src = (e.sources && e.sources[0]) || '?';
        const srcLabel = labelForEndpoint(src, layouted);
        html += '<li class="edge-item">' + escHtml(srcLabel) +
                ' <span class="edge-arrow">→</span> ' +
                escHtml(label) + '</li>';
      });
      html += '</ul>';
      if (incoming.length > 20) {
        html += '<p class="sidebar-more">… and ' +
                (incoming.length - 20) + ' more</p>';
      }
    }

    // 出边列表
    html += '<h3 class="sidebar-section">Outgoing (' + outgoing.length + ')</h3>';
    if (outgoing.length === 0) {
      html += '<p class="sidebar-empty-mini">No outgoing edges.</p>';
    } else {
      html += '<ul class="edge-list">';
      outgoing.slice(0, 20).forEach(function (e) {
        const tgt = (e.targets && e.targets[0]) || '?';
        const tgtLabel = labelForEndpoint(tgt, layouted);
        html += '<li class="edge-item">' + escHtml(label) +
                ' <span class="edge-arrow">→</span> ' +
                escHtml(tgtLabel) + '</li>';
      });
      html += '</ul>';
      if (outgoing.length > 20) {
        html += '<p class="sidebar-more">… and ' +
                (outgoing.length - 20) + ' more</p>';
      }
    }

    sidebarBody.innerHTML = html;
  }

  // 渲染边详情 (侧边栏主体)
  function renderEdgeDetails(edge, layouted, sidebarBody, sidebarTitle) {
    const p = edge.properties || {};
    const id = edge.id || '';
    const src = (edge.sources && edge.sources[0]) || '?';
    const tgt = (edge.targets && edge.targets[0]) || '?';
    const srcLabel = labelForEndpoint(src, layouted);
    const tgtLabel = labelForEndpoint(tgt, layouted);

    sidebarTitle.textContent = srcLabel + ' → ' + tgtLabel;

    let html = '<table class="sidebar-props">';
    html += propRow('ID', id);
    html += propRow('Timing', p.timing || 'N/A');
    html += propRow('Edge kind', p.edge_kind || 'N/A');
    html += propRow('Condition', p.condition || '(none)');
    html += propRow('Condition kind', p.condition_kind || 'N/A');
    const ctrl = (p.condition_signals || []).join(', ') || '(none)';
    html += propRow('Control signals', ctrl);
    html += propRow('CDC', p.cdc ? 'YES (跨时钟域)' : 'no');
    html += propRow('Cross-module', p.cross_module ? 'YES (跨模块)' : 'no');
    html += propRow('Path count', p.path_count || 1);
    if (p.color) html += propRow('Color', p.color);
    html += '</table>';
    sidebarBody.innerHTML = html;
  }

  // 辅助: 表格行 (text only)
  function propRow(label, value) {
    return '<tr><td class="prop-key">' + escHtml(label) +
           '</td><td class="prop-val">' + escHtml(value) +
           '</td></tr>';
  }

  // 辅助: 表格行 (HTML)
  function propRowHtml(label, valueHtml) {
    return '<tr><td class="prop-key">' + escHtml(label) +
           '</td><td class="prop-val">' + valueHtml + '</td></tr>';
  }

  // ---------------------------------------------------------------------
  // (Stage 4) 交互层: 搜索 / 节点类型过滤器 / CDC toggle
  // ---------------------------------------------------------------------
  let currentLayouted = null;  // 保存最近渲染的 layouted 给 filters 用

  // (Stage 23) 多选状态: Shift+click 加选, 普通 click 替换, Esc 清空
  const selectedNodes = new Set();

  function clearSelection() {
    selectedNodes.forEach(function (id) {
      const el = document.querySelector('.node[data-node-id="' + cssEscape(id) + '"]');
      if (el) el.classList.remove('selected');
    });
    selectedNodes.clear();
  }

  function cssEscape(s) {
    // CSS attribute selector 转义: 空格/引号
    if (window.CSS && CSS.escape) return CSS.escape(s);
    return String(s).replace(/(["'\\\s])/g, '\\$1');
  }

  function getSelectedNodesData() {
    if (!currentLayouted) return [];
    return Array.from(selectedNodes).map(function (id) {
      return (currentLayouted.children || []).find(function (c) {
        return c.id === id;
      });
    }).filter(Boolean);
  }

  function renderMultiSelectBanner(sidebarBody, sidebarTitle) {
    const count = selectedNodes.size;
    if (count < 2) return;  // 只在 2+ 时显示
    // 在 sidebarBody 顶部插入横幅
    let banner = sidebarBody.querySelector('.multi-select-banner');
    if (!banner) {
      banner = document.createElement('div');
      banner.className = 'multi-select-banner';
      sidebarBody.insertBefore(banner, sidebarBody.firstChild);
    }
    const list = Array.from(selectedNodes).slice(0, 5).join(', ') +
                 (count > 5 ? ` +${count - 5} more` : '');
    banner.innerHTML = `<b>📌 Selected ${count} nodes</b><br>` +
                       `<span class="multi-select-list">${escapeHtml(list)}</span><br>` +
                       `<small>Shift+click to add/remove • Esc to clear</small>`;
  }

  function getNodeKind(node) {
    return (node.properties && node.properties.kind) || '';
  }

  function getNodeLabel(node) {
    return (node.labels && node.labels[0] && node.labels[0].text) || node.id || '';
  }

  function applyFilters() {
    if (!currentLayouted) return;
    const query = (document.getElementById('search-input') || {}).value || '';
    const q = query.trim().toLowerCase();
    const showPort = (document.getElementById('show-port') || {}).checked;
    const showState = (document.getElementById('show-state') || {}).checked;
    const showOperator = (document.getElementById('show-operator') || {}).checked;
    const showLiteral = (document.getElementById('show-literal') || {}).checked;
    const cdcOn = (document.getElementById('toggle-cdc') || {}).dataset.on === 'true';

    let matchCount = 0;
    let visibleCount = 0;
    let totalNodes = 0;

    // 按节点过滤
    document.querySelectorAll('.node').forEach(function (g) {
      totalNodes++;
      const id = g.dataset.nodeId;
      const node = (currentLayouted.children || []).find(function (c) { return c.id === id; });
      if (!node) return;
      const kind = getNodeKind(node);
      const label = getNodeLabel(node);

      // kind 过滤
      let visible = true;
      if (kind === 'Port' && !showPort) visible = false;
      else if (kind === 'State' && !showState) visible = false;
      else if (kind === 'Operator' && !showOperator) visible = false;
      else if (kind === 'Literal' && !showLiteral) visible = false;

      // search 过滤 (case-insensitive substring match on label + id)
      const isMatch = !q || label.toLowerCase().indexOf(q) >= 0 || id.toLowerCase().indexOf(q) >= 0;
      if (q && isMatch) matchCount++;

      g.classList.toggle('dimmed', !visible);
      g.classList.toggle('hidden', !visible);
      g.classList.toggle('highlighted', q && isMatch && visible);
      if (visible) visibleCount++;
    });

    // 边过滤: CDC toggle + 隐含节点过滤 (两端有 hidden 节点的边也隐藏)
    const visibleNodes = new Set();
    document.querySelectorAll('.node:not(.hidden)').forEach(function (g) {
      visibleNodes.add(g.dataset.nodeId);
    });

    document.querySelectorAll('.edge').forEach(function (line) {
      const id = line.dataset.edgeId;
      const edge = (currentLayouted.edges || []).find(function (e) { return e.id === id; });
      if (!edge) return;
      const isCdc = edge.properties && edge.properties.cdc;

      // CDC toggle: CDC on 时高亮 (增加 stroke-width), off 时 dim (透明度降低)
      line.classList.toggle('cdc-highlighted', cdcOn && !!isCdc);
      line.classList.toggle('cdc-dimmed', !cdcOn && !!isCdc);

      // 两端节点都隐藏时, 边也隐藏
      const src = edge.sources && edge.sources[0];
      const tgt = edge.targets && edge.targets[0];
      const endpointsVisible = visibleNodes.has(src) || visibleNodes.has(tgt);
      line.classList.toggle('hidden', !endpointsVisible);
    });

    // 匹配计数
    const mc = document.getElementById('match-count');
    if (mc) {
      if (q) {
        mc.textContent = `${matchCount}/${totalNodes} match`;
      } else {
        mc.textContent = `${visibleCount}/${totalNodes} visible`;
      }
    }
  }

  function bindFilterControls() {
    const search = document.getElementById('search-input');
    if (search) search.addEventListener('input', applyFilters);

    ['show-port', 'show-state', 'show-operator', 'show-literal'].forEach(function (id) {
      const cb = document.getElementById(id);
      if (cb) cb.addEventListener('change', applyFilters);
    });

    const cdcBtn = document.getElementById('toggle-cdc');
    if (cdcBtn) {
      cdcBtn.addEventListener('click', function () {
        const on = cdcBtn.dataset.on === 'true';
        cdcBtn.dataset.on = on ? 'false' : 'true';
        cdcBtn.textContent = 'CDC: ' + (on ? 'off' : 'on');
        cdcBtn.classList.toggle('active', !on);
        applyFilters();
      });
    }
  }

  // ---------------------------------------------------------------------
  // (Stage 22) Mini-map — 右下角缩略图 + 视口框 + 点击跳转
  // ---------------------------------------------------------------------

  let minimapScale = 0.05;  // 主图 → 缩略图 比例
  const MINIMAP_W = 200;
  const MINIMAP_H = 140;

  function renderMiniMap() {
    if (!currentLayouted) return;
    const content = document.getElementById('minimap-content');
    const svg = document.getElementById('minimap-svg');
    const bg = document.getElementById('minimap-bg');
    if (!content || !svg || !bg) return;

    const w = currentLayouted.width || 600;
    const h = currentLayouted.height || 400;
    // 计算 minimap scale (适应 200x140 容器)
    const scaleX = MINIMAP_W / w;
    const scaleY = MINIMAP_H / h;
    minimapScale = Math.min(scaleX, scaleY);

    svg.setAttribute('viewBox', '0 0 ' + MINIMAP_W + ' ' + MINIMAP_H);
    bg.setAttribute('width', MINIMAP_W);
    bg.setAttribute('height', MINIMAP_H);

    // 渲染每个节点为小方块
    let inner = '';
    (currentLayouted.children || []).forEach(function (c) {
      const x = (c.x || 0) * minimapScale;
      const y = (c.y || 0) * minimapScale;
      const nw = Math.max((c.width || 10) * minimapScale, 2);
      const nh = Math.max((c.height || 10) * minimapScale, 2);
      const color = (c.properties && c.properties.color) || '#34495e';
      const kind = (c.properties && c.properties.kind) || '';
      const opacity = kind === 'Literal' ? '0.5' : '1';
      inner += '<rect x="' + x + '" y="' + y + '" width="' + nw +
               '" height="' + nh + '" fill="' + color + '" opacity="' + opacity + '"/>';
    });
    content.innerHTML = inner;
    updateMiniMapViewport();
  }

  function updateMiniMapViewport() {
    const viewport = document.getElementById('minimap-viewport');
    if (!viewport) return;
    // 主图 SVG 的当前可见区域 (根据 pan/zoom 反推)
    const svg = document.getElementById('graph-svg');
    if (!svg) return;
    const off = 20;
    const w = parseFloat(svg.getAttribute('width')) || 600;
    const h = parseFloat(svg.getAttribute('height')) || 400;
    // 主图坐标系中可见区域: [(0 - off - tx) / scale, ...]
    const visX = (-off - viewState.tx) / viewState.scale;
    const visY = (-off - viewState.ty) / viewState.scale;
    const visW = (w - 2 * off) / viewState.scale;
    const visH = (h - 2 * off) / viewState.scale;
    // 缩放到 minimap 坐标
    viewport.setAttribute('x', Math.max(0, visX * minimapScale));
    viewport.setAttribute('y', Math.max(0, visY * minimapScale));
    viewport.setAttribute('width', visW * minimapScale);
    viewport.setAttribute('height', visH * minimapScale);
  }

  function bindMiniMap() {
    const minimap = document.getElementById('minimap');
    if (!minimap) return;
    // 点击 minimap → 主图 pan 到对应位置 (让点击点居中)
    minimap.addEventListener('click', function (e) {
      const rect = minimap.getBoundingClientRect();
      const mx = e.clientX - rect.left;
      const my = e.clientY - rect.top;
      // minimap 坐标 → 主图坐标 (layouted 坐标系)
      const gx = mx / minimapScale;
      const gy = my / minimapScale;
      // 主图 SVG 尺寸 + offset
      const svg = document.getElementById('graph-svg');
      if (!svg) return;
      const off = 20;
      const w = parseFloat(svg.getAttribute('width')) || 600;
      const h = parseFloat(svg.getAttribute('height')) || 400;
      // 计算 pan 让 (gx, gy) 居中
      viewState.tx = w / 2 - off - gx * viewState.scale;
      viewState.ty = h / 2 - off - gy * viewState.scale;
      applyViewTransform();
      updateMiniMapViewport();
    });
  }

  // ---------------------------------------------------------------------
  // 启动 (GRAPH_DATA 由模板嵌入)
  // ---------------------------------------------------------------------
  if (typeof GRAPH_DATA !== 'undefined') {
    render(GRAPH_DATA).then(function (layouted) {
      currentLayouted = layouted;
      bindFilterControls();
      applyFilters();
      renderMiniMap();
      bindMiniMap();
    }).catch(function (err) {
      const container = document.getElementById('graph');
      if (container) {
        container.innerHTML =
          '<pre style="color:red">Layout error: ' +
          escapeHtml(err.message) + '</pre>';
      }
      console.error(err);
    });
  } else {
    console.error('[elk_viewer] GRAPH_DATA not found');
  }
})();