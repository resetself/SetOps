# SetOps

`SetOps` 是一个 Sublime Text 插件，用于对两个文件或两个缓冲区做按行集合运算。

当前支持 3 种操作：

- `Intersection`
- `Union`
- `Difference A 、 B`

其中 `Difference A 、 B` 会同时展示两个方向的差集结果：

- `A - B`
- `B - A`

## 功能说明

- 按行比较两个文件内容
- 自动去除每行首尾空白
- 自动忽略空行
- 自动去重，只保留第一次出现的行
- 结果在新窗口中打开
- 结果页为只读，避免误修改

## 结果窗口行为

### Intersection

- 打开一个新窗口
- 只创建一个结果页
- 页签名称为 `Intersection`

### Union

- 打开一个新窗口
- 只创建一个结果页
- 页签名称为 `Union`

### Difference A 、 B

- 打开一个新窗口
- 创建左右两个结果页
- 左侧页签名称为 `文件A名称 (A-B)`
- 右侧页签名称为 `文件B名称 (B-A)`

## 使用方式

### 1. 标签页右键菜单

提供两个入口：

- `Operation with...`
- `Operation with Active Tab`

说明：

- `Operation with...`：以当前右键点击的标签页为基准，再选择另一个文件，然后选择具体操作
- `Operation with Active Tab`：以当前右键点击的标签页和当前活动标签页直接做运算

### 2. 编辑区右键菜单

提供以下入口：

- `Operation with...`
- `Operation with Active Tab`
- `Choose Two Open Files...`

### 3. 命令面板

命令面板中可执行：

- `SetOps: Choose Two Open Files...`

### 4. 侧边栏

在侧边栏中同时选中两个文件后，右键执行：

- `Operation with...`

## 操作语义

### Intersection

返回同时出现在 A 和 B 中的行。

### Union

返回 A 和 B 的并集。

输出顺序规则：

- 先保留 A 中出现的行
- 再追加 B 中存在但 A 中不存在的行

### Difference A 、 B

会同时输出两个方向的差集：

- `A - B`：只在 A 中出现、不在 B 中出现的行
- `B - A`：只在 B 中出现、不在 A 中出现的行

## 行处理规则

所有操作统一使用以下规则：

1. 按行拆分文本
2. 对每一行执行 `strip()`
3. 删除空行
4. 删除重复行
5. 再进行集合运算

这意味着下面两行会被视为相同：

```text
apple
  apple
```

## 安装方式

### 手动安装

将整个 `SetOps` 目录放到 Sublime Text 的 `Packages` 目录下。

常见路径示例：

- macOS: `~/Library/Application Support/Sublime Text/Packages/SetOps`
- Windows: `%AppData%\\Sublime Text\\Packages\\SetOps`
- Linux: `~/.config/sublime-text/Packages/SetOps`

放置完成后，重新启动 Sublime Text，或执行 `Preferences: Browse Packages` 后确认目录结构正确。

## 目录结构

当前插件的核心文件如下：

- `setops.py`：插件主逻辑
- `Tab Context.sublime-menu`：标签页右键菜单
- `Context.sublime-menu`：编辑区右键菜单
- `Side Bar.sublime-menu`：侧边栏右键菜单
- `Default.sublime-commands`：命令面板入口

## 适用场景

- 比较两个接口清单的交集
- 合并两个去重后的 ID 列表
- 检查文件 A 比文件 B 多了哪些配置项
- 检查两个文本列表互相缺少哪些内容

## 注意事项

- 当前是按文本行做处理，不是按 JSON、CSV、YAML 结构解析
- 结果视图是只读的 scratch view，不会保存回原文件
- 若两个输入实际上是同一个文件，插件会拒绝执行

## 后续可扩展方向

- 支持中文菜单文案
- 支持自定义行归一化规则
- 支持忽略大小写
- 支持排序后再输出结果
