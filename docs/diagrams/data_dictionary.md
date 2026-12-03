# Harbour LMS 資料字典（組員 E）

示範資料由 `db_seed.py` 寫入。本文件說明九張表的欄位，以及示範庫裡固定會出現的內容。表結構以需求說明書第 6 章與第 3.8 節為準；`db.py` 建表後呼叫 `seed(conn)`。

## 怎麼灌進資料庫

`db.py` 建完表、尚未 commit 或已 commit 都可以，只要九張表存在且 `warehouses` 是空的：

```python
from db_seed import seed
seed(conn)
```

`seed` 成功後會自己 `commit`。`warehouses` 已有資料時直接返回，不會重灌。要重來就刪掉 `lms.db` 再執行 `python db.py`。

隨機數只用 `random.Random(350020)`，不碰全域 `random`。「今日」是 `Asia/Hong_Kong`（UTC+8）的日期。同一天、同一份程式，任何機器得到同一組列。可以直接傳入日期做重現：`seed(conn, date(2026, 12, 4))`。

## 示範庫裡有什麼

| 項目 | 內容 |
| --- | --- |
| 倉庫 | 1 間：`HK-KC` 葵涌倉庫，香港 |
| 月台 | 6 個：`D1-1` `D1-2` `D1-3` 常溫，`D1-4` `D1-5` 冷鏈，`D1-6` 散裝。作業中的月台為 `BUSY`，其餘 `FREE` |
| 服務 | 標準卸貨 45 分／常溫、快速越庫 30 分／常溫、冷鏈卸貨 60 分／冷鏈、散裝打盤 90 分／散裝 |
| 客戶 | 8 間公司，見下方名單 |
| 使用者 | 閘口操作員林國華、月台操作員黃美儀、主管何柏文、管理員張雅琳，皆為 `ACTIVE`。另有已停用操作員陳永康，並有一筆 `SUSPENDED` 事件 |
| 歷史 | 今日往前 21 天（三週）。星期日不排班；其餘日子每個月台上午 08:30、下午 13:30 各一筆 |
| 未來 | 今日往後 14 天（兩週）。星期日不排班；其餘日子每個月台 10:00 一筆，狀態只有 `REQUESTED` 或 `CONFIRMED` |
| 今日 | 下面 14 筆固定劇本，不走隨機 |

以 2026-12-04 為今日時，全庫為 302 筆預約、197 張排隊票、466 筆通知、2625 筆事件。歷史狀態大約七成五準時完成、一成逾時完成（`completed_at` 晚於 `slot_end` 加 15 分鐘）、其餘取消或未到場。換一天，星期日的位置會改變歷史筆數的分布，今日劇本不變。

服務的月台類型一定與所指派月台相同。同一月台的時段不重疊。車牌存成大寫、去掉空白與連字號。預約編號 `APT-年份-四位流水號`，排隊號碼 `Q月日-兩位當日序號`。

通知只寫 `in_app`。`BOOKING_CONFIRMED` 在確認時寫入，`QUEUE_CALLED` 在叫號時寫入，`NO_SHOW_WARNING` 在未到場或跳過時寫入，`RESCHEDULED` 只出現在今日那筆改期預約。`REMINDER` 留給 v1.1，示範資料不產生。每一筆狀態變更都有對應的 `events` 列，只新增、不修改。

若資料表沒有 `weight_kg`、`fee`、`origin`、`destination`、`note` 或 `phone`，種子會跳過該欄；有這些欄（且為必填）時會寫入。`fee` 在需求書第 3.8.3 節，ER 圖未列出。

### 客戶

| 姓名 | 公司 | 聯絡人 | 電話 |
| --- | --- | --- | --- |
| 陳曉彤 | 珠江電子有限公司 | 陳小姐 | 9123 4471 |
| 李俊傑 | 港灣物流 | 李先生 | 6234 1108 |
| 張詠詩 | 新界冷鏈 | 張小姐 | 9340 2281 |
| 王志強 | 維多利亞散貨 | 王先生 | 5128 7740 |
| 劉家豪 | 青衣快運 | 劉先生 | 6651 3092 |
| 周凱琳 | 觀塘五金 | 周小姐 | 9782 4415 |
| 吳啟明 | 沙田食品 | 吳先生 | 5430 8861 |
| 鄭慧妍 | 屯門建材 | 鄭小姐 | 6127 5503 |

### 今日劇本

排隊號碼的月日隨「今日」改變。下表是 2026-12-04 的號碼。叫下一台應叫到最早簽到的 `WAITING` 票：`Q1204-08`、屯門建材、`TM2844`、月台 `D1-1`。當時 `D1-2` 與 `D1-4` 為 `BUSY`。

| 時段 | 月台 | 車牌 | 公司 | 服務 | 預約狀態 | 排隊票 |
| --- | --- | --- | --- | --- | --- | --- |
| 08:00–08:45 | D1-2 | CH1008 | 港灣物流 | 標準卸貨 | NO_SHOW | — |
| 08:00–08:45 | D1-1 | HG2001 | 珠江電子有限公司 | 標準卸貨 | COMPLETED | Q1204-01 DONE |
| 08:00–09:30 | D1-6 | VB6600 | 維多利亞散貨 | 散裝打盤 | COMPLETED | Q1204-02 DONE |
| 08:15–09:00 | D1-3 | CH4182 | 港灣物流 | 標準卸貨 | COMPLETED（逾時） | Q1204-03 DONE |
| 09:30–10:00 | D1-1 | TY2291 | 青衣快運 | 快速越庫 | CHECKED_IN | Q1204-04 SKIPPED |
| 10:00–10:45 | D1-2 | KT7350 | 觀塘五金 | 標準卸貨 | IN_SERVICE | Q1204-05 IN_SERVICE |
| 10:00–11:00 | D1-4 | CL9012 | 新界冷鏈 | 冷鏈卸貨 | IN_SERVICE | Q1204-06 IN_SERVICE |
| 11:00–12:00 | D1-5 | ST1568 | 沙田食品 | 冷鏈卸貨 | CHECKED_IN | Q1204-07 CALLED |
| 12:00–12:45 | D1-1 | TM2844 | 屯門建材 | 標準卸貨 | CHECKED_IN | Q1204-08 WAITING |
| 12:30–13:15 | D1-3 | HG8843 | 珠江電子有限公司 | 標準卸貨 | CHECKED_IN | Q1204-09 WAITING |
| 13:00–14:30 | D1-6 | VB2290 | 維多利亞散貨 | 散裝打盤 | CHECKED_IN | Q1204-10 WAITING |
| 13:00–14:00 | D1-4 | CL5521 | 新界冷鏈 | 冷鏈卸貨 | CONFIRMED（已改期） | — |
| 14:00–14:30 | D1-2 | TY6604 | 青衣快運 | 快速越庫 | CONFIRMED | — |
| 14:00–15:00 | D1-5 | ST7730 | 沙田食品 | 冷鏈卸貨 | REQUESTED | — |

## 資料表

時間一律存文字 `yyyy-MM-dd HH:mm`（不含秒，與 `db.py` 的時段檢查一致），時區是香港本地時間，不另存時區欄位。主鍵 `id` 由資料庫自動遞增，不可由使用者指定。

### warehouses

| 欄位 | 型別 | 必填 | 說明 |
| --- | --- | --- | --- |
| id | INTEGER | 是 | 主鍵 |
| code | TEXT | 是 | 倉庫代碼，全庫唯一。格式：兩碼地區-兩碼簡稱，大寫，不含空白。例：`HK-KC` |
| name | TEXT | 是 | 倉庫名稱。例：葵涌倉庫 |
| city | TEXT | 是 | 城市。例：香港 |

v1 只使用一間倉庫。

### docks

| 欄位 | 型別 | 必填 | 說明 |
| --- | --- | --- | --- |
| id | INTEGER | 是 | 主鍵 |
| warehouse_id | INTEGER | 是 | 外鍵 → warehouses.id。同一倉庫內 `code` 唯一 |
| code | TEXT | 是 | 月台代碼。格式 `D` + 倉庫序號 + `-` + 月台序號。例：`D1-2` |
| dock_type | TEXT | 是 | `DRY` 常溫、`COLD` 冷鏈、`BULK` 散裝 |
| status | TEXT | 是 | `FREE` 空閒、`BUSY` 作業中。由開始作業與完成作業切換 |

### services

| 欄位 | 型別 | 必填 | 說明 |
| --- | --- | --- | --- |
| id | INTEGER | 是 | 主鍵 |
| name | TEXT | 是 | 服務名稱。例：標準卸貨 |
| duration_min | INTEGER | 是 | 預設作業時間，5–480 分鐘。`slot_end = slot_start + duration_min` |
| dock_type | TEXT | 是 | 必須指派同類型月台。`DRY`、`COLD`、`BULK` |

### clients

| 欄位 | 型別 | 必填 | 說明 |
| --- | --- | --- | --- |
| id | INTEGER | 是 | 主鍵 |
| name | TEXT | 是 | 客戶名，1–60 字。例：陳曉彤 |
| company | TEXT | 是 | 公司名稱，1–80 字。例：珠江電子有限公司 |
| contact | TEXT | 是 | 聯絡人，1–40 字。例：陳小姐 |
| phone | TEXT | 否 | 8–20 字，至少 8 位數字，可含空白、`+`、`-`、括號 |

### users

| 欄位 | 型別 | 必填 | 說明 |
| --- | --- | --- | --- |
| id | INTEGER | 是 | 主鍵 |
| name | TEXT | 是 | 顯示名稱，同時寫進 `events.actor` |
| email | TEXT | 是 | 小寫，全庫唯一，最長 120。例：`gate.operator@hk-kc.example` |
| role | TEXT | 是 | `OPERATOR`、`SUPERVISOR`、`ADMIN` |
| warehouse_id | INTEGER | 是 | 外鍵 → warehouses.id |
| status | TEXT | 是 | `ACTIVE`、`SUSPENDED`。停用與恢復由管理員執行，並寫入 events |

v1 不預先配置密碼，登入留到 v1.1。陳永康為 `SUSPENDED`，其餘為 `ACTIVE`。停用事件的執行者是張雅琳。

### appointments

| 欄位 | 型別 | 必填 | 說明 |
| --- | --- | --- | --- |
| id | INTEGER | 是 | 主鍵 |
| ref | TEXT | 是 | 預約編號，全庫唯一，不可修改。`APT-YYYY-NNNN`，例：`APT-2026-0224` |
| client_id | INTEGER | 是 | 外鍵 → clients.id |
| warehouse_id | INTEGER | 是 | 外鍵 → warehouses.id |
| dock_id | INTEGER | 否 | 外鍵 → docks.id。示範資料每一筆都已指派 |
| service_id | INTEGER | 是 | 外鍵 → services.id |
| slot_start | TEXT | 是 | 時段開始 |
| slot_end | TEXT | 是 | 時段結束。同一月台不可與另一筆有效預約重疊 |
| plate | TEXT | 是 | 車牌，4–8 碼，只含 `A–Z` 與 `0–9`。例：`HG2001` |
| origin | TEXT | 是 | 起點，1–60 字 |
| destination | TEXT | 是 | 終點，1–60 字，與起點不同 |
| weight_kg | REAL | 是 | 0.1–30000，最多一位小數 |
| status | TEXT | 是 | 見下方預約狀態 |
| created_at | TEXT | 是 | 建立時間 |
| checked_in_at | TEXT | 否 | 簽到時間。`CHECKED_IN`、`IN_SERVICE`、`COMPLETED` 才有值 |
| completed_at | TEXT | 否 | 完成時間。只有 `COMPLETED` 有值 |
| note | TEXT | 否 | 最多 200 字。改期那筆為「已改期至所示時段」 |

`fee`（港幣，最多兩位小數）只在資料表真有此欄時寫入。

預約狀態只允許下列轉換，其餘拒絕：

| 狀態 | 意義 | 可轉到 |
| --- | --- | --- |
| REQUESTED | 已建立，尚未確認 | CONFIRMED、CANCELLED |
| CONFIRMED | 已確認，等待到場 | CHECKED_IN、CANCELLED、NO_SHOW |
| CHECKED_IN | 已簽到並取得排隊票 | IN_SERVICE、NO_SHOW |
| IN_SERVICE | 作業中，月台為 BUSY | COMPLETED |
| COMPLETED | 已完成 | — |
| CANCELLED | 已取消。簽到之後不可取消 | — |
| NO_SHOW | 超過寬限未到場 | — |

準時完成：`completed_at` 不晚於 `slot_end` 加 15 分鐘。

### queue_tickets

| 欄位 | 型別 | 必填 | 說明 |
| --- | --- | --- | --- |
| id | INTEGER | 是 | 主鍵 |
| appointment_id | INTEGER | 是 | 外鍵 → appointments.id。一筆預約最多一張未結束票（`WAITING`、`CALLED`、`IN_SERVICE`） |
| number | TEXT | 是 | `QMMDD-NN`，例：`Q1204-08`。當日序號由簽到時間排序，每日從 01 起算 |
| issued_at | TEXT | 是 | 發號時間，等於預約的 `checked_in_at` |
| called_at | TEXT | 否 | 叫號時間。`CALLED` 之後才有 |
| started_at | TEXT | 否 | 開始作業時間。`IN_SERVICE` 與 `DONE` 才有 |
| closed_at | TEXT | 否 | 結束時間。`DONE` 等於 `completed_at`；`SKIPPED` 為跳過時間 |
| status | TEXT | 是 | `WAITING`、`CALLED`、`IN_SERVICE`、`DONE`、`SKIPPED` |

排隊狀態：`WAITING` → `CALLED` → `IN_SERVICE` → `DONE`。`WAITING` 或 `CALLED` 可轉為 `SKIPPED`。

### notifications

| 欄位 | 型別 | 必填 | 說明 |
| --- | --- | --- | --- |
| id | INTEGER | 是 | 主鍵 |
| appointment_id | INTEGER | 是 | 外鍵 → appointments.id |
| kind | TEXT | 是 | `BOOKING_CONFIRMED`、`REMINDER`、`QUEUE_CALLED`、`NO_SHOW_WARNING`、`RESCHEDULED` |
| channel | TEXT | 是 | `email`、`sms`、`in_app`。v1 示範只寫 `in_app` |
| sent_at | TEXT | 是 | 寫入時間。不提供人工編輯 |

### events

| 欄位 | 型別 | 必填 | 說明 |
| --- | --- | --- | --- |
| id | INTEGER | 是 | 主鍵 |
| entity | TEXT | 是 | 對象類型：`appointment`、`queue_ticket`、`dock`，以及使用者管理的 `user` |
| entity_id | INTEGER | 是 | 該對象的 id |
| action | TEXT | 是 | 狀態名稱，或 `DOCK_ASSIGNED`、`RESCHEDULED` 這類動作代碼 |
| actor | TEXT | 是 | 執行者姓名。示範資料為林國華（閘口）、黃美儀（月台）、何柏文（確認與改期） |
| ts | TEXT | 是 | 發生時間 |
| note | TEXT | 否 | 說明。例：指派月台 D1-1、閘口簽到、完成作業 |

此表只可新增。預約詳情的稽核軌跡是 `entity = 'appointment'` 且 `entity_id` 等於該預約，依 `ts`、`id` 排序。

## 關聯

- 倉庫 1 對 N 月台、使用者、預約
- 客戶 1 對 N 預約
- 服務 1 對 N 預約
- 月台 1 對 N 預約
- 預約 1 對 0..1 張未結束排隊票，完成或跳過後仍保留該票
- 預約 1 對 N 通知
- 預約、排隊票、月台、使用者的變更各 1 對 N 事件
