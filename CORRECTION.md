# 实听重报勘正

## 办理字段

三个新增入口沿用 README.md 的 POST JSON 与标识格式。`issue_nos` 内的值是向 `/issue` 提交的 `request_no`，数组必须恰有两个不同的值。传入顺序不影响稿序。复核员用这个请求确认两张首执对应同一次真实实听。两次独立实听即使来自同一原片、文字相同，也可各自作为依据。

| 路径 | 请求字段 | 成功响应 |
| --- | --- | --- |
| `/coalesce` | `revision`, `request_no`, `issue_nos` | `revision`, `report_no`, `policy` |
| `/correction-status` | `report_no` | `revision`, `report_no`, `policy`, `repair_receipt_no`, `lines` |
| `/revalidate` | `report_no`, `request_no`, `line_id`, `occurrence` | 勘正成功时的查询件，含非空 `repair_receipt_no` 和两条有效依据 |

`policy` 的值为 `retain_earlier`（先保留稿序靠前一条）或 `resolve_pair`（两条一起核清）。服务选用一种并在各重报件中公布。两笔重报的原任次合计只可支撑一条当前在用讲词。使用原据的条目仍认自己首执所载任次在该条上的具名覆盖。

查询件中的 `lines` 按稿序列两条，每项含 `line_id`、`issue_no`、`status` 和 `effective_basis`。`issue_no` 是原 `/issue` 的请求号。`status` 为 `active` 或 `needs_basis`。有效依据为含 `occurrence`、`occurrence_order`、`clip_id` 和 `source` 的对象，待补时为 `null`。补齐前 `repair_receipt_no` 为 `null`。补据使用 `/listen` 已登记的任次，须以重报核认之后实际登记为准。

两个写入口各自核对 `request_no`。成功号同参重投返回首次响应，改参或业务冲突返回 409。未办成的原号可同参续办。未知稿版、发行号、重报号或所报稿版内的任次返回 404。请求格式错误返回 400。已知原发行号与所报稿版不符、引用非必发讲词、另办重报或另办已结补据均属业务冲突。

## 新旧封册

新 `/seal` 沿用 409 `edition_incomplete` 和 `missing`。待补条目与普通未签的必发条目一起按稿序列入 `missing`。补齐后新册的受影响条目保留原 `receipt`，并附 `correction` 对象，内含 `report_no`、`repair_receipt_no` 和 `effective_basis`，与本次生效勘正件的对应条目一致。`/delivery` 和相同稿版、交付号的 `/seal` 重投返回该册封存时的内容。原 `/receipt` 和成功 `/issue` 重投继续按原号返回首执。

## 请求样例

`python3 -B correction_rehearsal.py fixture example.sqlite3` 在一个新文件中通过普通入口准备旧册，输出稿版、补听原片标识、旧册和两个原首执。`python3 -B correction_rehearsal.py start --database example.sqlite3 --port 8765` 可启动这份样件。A、B 是必发项，原发行号为 `issue-A`、`issue-B`，实听 p、q 分别覆盖 A、B，旧册号为 `first-book`。样件另含核认前已登记且未占用的 `u`，它覆盖 B。C、D 为可选讲词。

- 向 `/coalesce` 提交 `{"revision":1,"request_no":"report-1","issue_nos":["issue-B","issue-A"]}`，再按返回的 `report_no` 查当前资格。申请新交付号时，`retain_earlier` 的 `missing` 为 `["B"]`，`resolve_pair` 为 `["A","B"]`。`first-book` 仍可复领；用 `u` 补 B 返回 409。
- 核认后沿原 `/listen` 用样件输出的补听原片登记 `r`，`line_ids` 为 `["A"]`。向 `/revalidate` 传重报号、未使用的请求号、`line_id` 为 `A`、`occurrence` 为 `r`。`retain_earlier` 返回 409，`resolve_pair` 可签且新册的有效依据为 A/r、B/q。
- 从另一个未办理勘正的新样件开始。核认后登记 `s`，实际覆盖 B、C、D，再用 `/admit` 为 C 取得准入。用 `s` 补 B 返回 409。登记只覆盖 C 的 `t` 后原号续办，两种口径都可补 B。C 的首签使用 `t`，只有 `s` 可作候选的 D 无法获得新准入。新册的 A、B 对应原首执 p、q 和有效依据 p、s。服务重开后可以核对新旧册和原号复领。

服务公布口径由环境变量 `QINGXI_CORRECTION_POLICY` 固定，全体重报沿用同一种；缺省为 `retain_earlier`，可设为 `resolve_pair`。核认时写入重报件并在该件各响应中公布。

## 运行

`.pointwise-runtime.json` 声明版本 1 的 API 运行入口。`setup` 是准备命令的参数数组列表，`start`、`verify` 和 `demo` 各是一个参数数组。启动入口使用平台传入的 `${POINTWISE_HOST}` 和 `${POINTWISE_PORT}`，监听 `127.0.0.1`，`GET /ready` 用于就绪检查。基线的 `verify` 执行原完整回归（含勘正场景），`demo` 执行原工作日场景。`python3 -B correction_rehearsal.py check` 用独立临时库创建上述旧册，重开后核对原首执和旧册。
