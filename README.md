# 青溪口述读物发行服务

工作室编辑把定稿、稿序、必发范围和试听片清单交给发行服务。复核员按原片登记一次实听，校对员据候选申请准入，发行员逐条签发，柜台按稿序封存已发内容。换班时，已办结果可以按原号领取。

## 运行

需要 Python 3.11 标准库。在仓库根目录执行以下命令。

```sh
python3 -B check_project.py
python3 -B workday.py
python3 -B -m edition.service --database workroom.sqlite3 --port 8765
```

第一条命令运行完整回归。第二条在独立临时库启动环回服务，走完录稿、实听、准入、缺签核对、签发、封存和重开复领。第三条启动使用指定 SQLite 文件的服务，监听 `127.0.0.1`。数据库重复初始化保留既有记录。样例由第二条命令提交，服务启动时库中只有结构和已有数据。

## 接口

八个基础路径都接收 `POST` 和 `Content-Type: application/json`，请求体为一个 UTF-8 JSON 对象，每次至多 1 MiB。表中列出的字段为完整请求字段。稿版号为服务分配的正整数。讲词标识、原片本地标识、任次和各类原号使用最多 128 字符的非空可打印字符串，首尾无空白。标题最多 256 字符，正文、原片出处和实听文本最多 4000 字符。稿序从 1 起连续，提交顺序就是稿序。

另有三条勘正路径，详见 CORRECTION.md。

| 路径 | 请求字段 | 成功结果 |
| --- | --- | --- |
| `/freeze` | `title`, `lines`, `clips` | `revision` 和该稿的原片标识列表 `clips` |
| `/listen` | `revision`, `clip`, `occurrence`, `heard_text`, `line_ids` | `revision`, `occurrence`, `occurrence_order`, `clip_id`, `source`, `heard_text`, `line_ids` |
| `/candidates` | `revision`, `line_id` | `revision`, `line_id`, `candidates`。每条含稿版、任次、登记序、原片本地标识、出处和实听文本 |
| `/admit` | `revision`, `line_id`, `request_no` | `revision`, `line_id`, `request_no`, `approved` |
| `/issue` | `revision`, `line_id`, `request_no` | 首执，含 `revision`, `line_id`, `request_no`, `receipt_no`, `occurrence`, `occurrence_order`, `clip_id`, `source` |
| `/receipt` | `request_no` | 同一份首执 |
| `/seal` | `revision`, `delivery_no` | 封存件，含 `revision`, `delivery_no`, `entries`。每条含 `position`, `line_id`, `text`, `receipt` |
| `/delivery` | `delivery_no` | 同一份封存件 |

`/freeze` 的 `lines` 至少有一条记录。每条包含 `line_id`、`position`、`text`、布尔型 `required`。`clips` 可以为空，每片包含 `clip_id`、`source`、布尔型 `available`、`line_ids`。片内讲词须属于本稿版，清单内标识不能重复。`source` 是用于追溯的原片引用，由编辑提交。`/freeze` 返回的每个原片标识都是形如 `{"revision":1,"clip_id":"walk"}` 的对象，可直接作 `/listen` 的 `clip`。同本地标识在不同稿版上的原片各有身份。

一次实听至少实际覆盖一个具名讲词，范围须落在该原片的允许范围内。任次在所属稿版内唯一，`occurrence_order` 由服务按登记顺序生成。同一原片的相同实听文本有两次独立发生时，使用两个不同的任次。候选按登记序展示全部合格实听，包含已正式被采用的历史记录。已知讲词无实听时返回空列表。

准入只记录讲词获准。服务排除正式占用，把新申请和现有待签讲词放在同一候选关系中核对，要求每条都能取一个互异任次。可行时写入承诺，不持久指定暂用任次。首次签发从可行分配中选定本条的正式任次并写入首执。稿序和登记序用于稳定遍历，多个可行结果均可。写请求在读取业务状态前开启 SQLite 写事务，成功提交后才发送结果。

准入、签发和交付分别使用自己的原号。已有决定或结果优先按原号核对，同参该次原样返回，异参返回 `request_conflict` 或 `delivery_conflict`。准入业务拒绝也保存，补到实听后须用新准入号。已经获准的讲词换准入号可以取得成功决定，承诺仍只有一项。签发失败的原号可以续办，已签讲词用另一发行号请求首签返回 `already_issued`。

封存要求每条必发讲词已有首执，缺项按稿序返回 `edition_incomplete` 和 `missing`，该交付号仍可在补齐后办理。封存件包含办理时已正式签发的全部条目，按冻结稿序保存。更晚的签发或冻结新版不会改变已封存内容。交付查询直接读取该快照。

| HTTP 状态 | 含义 |
| --- | --- |
| 200 | 请求成功，含同参复领 |
| 400 | JSON 或字段不合格，稿序、原片引用、所属稿版或覆盖校验失败 |
| 404 | 操作、稿版、讲词、原片、首执或交付不存在。未办成的发行号返回 `receipt_not_found` |
| 409 | 业务冲突，包括无完整独立分配、未准入、已签发、原号异参、任次重复或交付缺签 |
| 413 / 415 | 请求体过大或媒体类型不受理 |
| 500 / 503 | 持久化失败或数据库暂忙 |

## 回归场景

- `tests/test_preparation.py` 覆盖同文异次、无部分冻稿、实际具名覆盖、片外覆盖、错版及同名原片、空候选和未知标识。
- `tests/test_publication.py` 覆盖独立候选、真正短缺、原号固定、正式占用、双向签发、三条连续换配、两种请求先后、失答和重复初始化。
- `tests/test_handoff.py` 覆盖待签缺项、补签后原号封存、签发反序时的稿序和跨版历史来源。
- `tests/test_correction.py` 覆盖重报核认两种口径、待补缺项、补据槽、占用与保留、他人待签依据和重开复领。
