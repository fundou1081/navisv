# navisv 已知问题 & 路线图

## P0 - 必须解决

### 1. slang-netlist 拼接表达式不建模数据依赖
- **现象**: `assign {a, b, c} = {x, y, z}` 中 x→a 的路径丢失
- **根因**: slang-netlist 将拼接表达式视为整体，不拆分内部依赖
- **影响**: 涉及拼接赋值的信号路径追踪失败
- **方案**: 从 AST 解析拼接表达式，按位宽拆分后补建边
- **状态**: ✅ 已解决 (ConditionAnnotator)

### 2. slang-netlist 中间节点无出边
- **现象**: `Conditional(452) → Assignment(454)` 是死端，无出边
- **根因**: slang-netlist 生成的 netlist 中，条件块内的赋值节点只有入边没有出边
- **影响**: always_ff 中 if/else 分支的赋值路径断开
- **方案**: 在 `_add_edges` 中递归穿透中间节点，连接源到最终目标
- **状态**: ✅ 已解决 (ConditionAnnotator + _resolve_intermediate_path)

### 3. 路径追踪 2 个残留 "not_found" (已分析确认非 bug)
- **uart_controller.s_apb_paddr_i → tx_bit_cnt_o**: 设计上无直接路径（paddr 是地址总线）
- **uart_controller.uart_rx_i → rx_fifo_data_o**: 测试路径缺少模块前缀（应用 uart_rx.rx_fifo_data_o）
- **状态**: 已关闭，无需修复

## P1 - 重要

### 4. OpenTitan 编译支持
- **现象**: 依赖链极深 (40+ 文件), 包/宏/模块相互依赖
- **解决**: SlangDriver 支持 `--single-unit` 模式 + 迭代式依赖收集
- **结果**: OpenTitan UART 编译成功 (40 文件, 2290 节点, 0 errors)
- **状态**: ✅ 已解决

### 5. 接口跨模块连接未建模
- **现象**: `modport` 信息提取了，但接口信号的跨模块连接未建立
- **影响**: 通过接口连接的模块间路径追踪失败
- **方案**: 解析接口实例化 + modport 绑定，自动补建跨模块边

### 6. 多文件自动发现增强
- **现状**: 自动扫描 + 递归发现已在 `6f56dd7` 主动删除，改用显式 `--filelist`；跨文件宏用 `--single-unit`
- **待做**: 是否重新引入 include 解析 + 递归扫描需重新决策

## P2 - 优化

### 7. 增量构建
- **现状**: `CacheManager` 已实现整图级缓存（编译输入 hash）；缓存未命中时仍全量构建
- **方案**: 细粒度增量（只重建变化模块）尚未实现

### 8. 信号名模糊匹配
- **现状**: 已支持精确 / `*` / `?` / 前缀 / 叶子名四级解析；未知与歧义信号 CLI 严格报错
- **待做**: 大小写不敏感匹配

### 9. CoverGroup 未完善
- option 解析返回空 dict
- sample 事件返回 None
- 关联信号覆盖检查 (依赖 DesignGraph)

### 10. 接口支持增强
- Interface 内部信号不参与路径追踪
- 跨模块 interface 连接未建模

## P3 - 远期

### 11. CDC 完整分析
### 12. Enum/Struct 完整类型系统
### 13. CLI 交互式模式
### 14. 仿真集成 (波形查看器)
### 15. 代码生成 (从约束生成 SV)
