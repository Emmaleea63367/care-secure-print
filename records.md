# 保密格口现场资料
纸面材料以 `job` 和 `rev` 标识，所属 `scope` 对应政策。每页有 `page` 和合成正文。纸页逐张计格口容量，一份交接只在同个保密格内交付。 `policy` 是所在区域当前允许的班次、取件岗位、清场岗位和页面范围。后续更正材料版本和政策版本分别声明。
`bins.health` 为 `ready` 或 `maintenance`，只有 `kind=protected` 是保密格。 `printer` 按请求、材料版本、格口报告 `accepted`、`unknown`、`partial`、`printed`、`collected` 或 `cleared`。已知部分出纸的 `pages` 表示实际存在纸，未知页是否还存在不能靠张数推断。清场回报可用 `confirmed_absent` 明确排除并未产出的页。取件或清场回报的岗位和纸面范围明确，不合资格的回报不能完成核销。机器可由同一格多次回报分页清场。 `cache` 单独回报内存副本 `present` 和 `destroyed`。

对端操作与随请求提供的业务键如下。完整请求还带有交换协议的 id。

- `reserve-cell` 对应 `job`、`rev`、`cell`、`shift`。
- `print-private` 对应 `job`、`rev`、`cell`、`pages`。
- `release-cell` 对应 `job`、`rev`、`cell`、`role`、`shift`。
- `purge-cache` 对应 `job`、`rev`、`copies`。
- `confirm-clearing` 对应 `job`、`rev`、`cell`、`sheets`、`role`。
