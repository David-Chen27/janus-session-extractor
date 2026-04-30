# janus-session-extractor

Python CLI 工具，從大型、已 rotate 的 Janus WebRTC Server log 檔案中，提取指定 session ID 的所有相關 log 記錄。輸出原始 log 及結構化摘要報告。

## 環境需求

- Python 3.10+
- 無外部依賴（純 stdlib）

## 設定

```bash
git clone <repo-url>
cd janus-session-extractor

# 將 Janus log 檔案放在 logs/server-logs/ 目錄下
# 支援的檔名格式：
#   janus.log
#   janus.log-YYYYMMDDHHNN
#   janus.log-YYYYMMDDHHNN.gz
```

## 使用方式

```bash
# 基本用法 — 掃描 ./logs/server-logs/，輸出到 ./output/
python -m extractor --session 5403822363464006

# 指定 log 目錄
python -m extractor --session 5403822363464006 --logs /path/to/logs/

# 依事件類型過濾
python -m extractor --session 5403822363464006 --filter keepalive
python -m extractor --session 5403822363464006 --filter disconnect,webrtc

# 控制輸出格式（預設：both）
python -m extractor --session 5403822363464006 --output raw
python -m extractor --session 5403822363464006 --output summary
python -m extractor --session 5403822363464006 --output both

# 列出可用的 filter 群組
python -m extractor --list-filters
```

## 輸出

執行後產生：

| 檔案 | 內容 |
|---|---|
| `output/{session_id}_raw.log` | 所有符合的 log 行，按時間順序排列 |
| `output/{session_id}_summary.txt` | 結構化事件時間軸表格 |

摘要表格同時會印到 stdout。掃描進度會輸出到 stderr。

### 摘要範例

```
[Janus Session Analysis Report]
Session ID: 5403822363464006
Handles:    [2493762975633924]

TIME (2026-04-30)    | EVENT TYPE          | SUMMARY
====================================================================================
10:52:36             | SESSION_CREATED     | Creating new session: 5403822363464006
10:52:36             | HANDLE_CREATED      | handle: 2493762975633924
10:52:36             | JOIN                | room: 3208, display: CAM-C8D-03
10:52:36             | PUBLISH             | audio: true, video: true
10:53:36–11:59:36    | KEEPALIVE           | (recurring, 89 total)
12:00:03             | SESSION_DESTROYED   | Destroying session 5403822363464006
====================================================================================
Total duration: ~67 minutes | Total lines matched: 312
```

## Filter 群組說明

| Filter 值 | 包含的事件類型 |
|---|---|
| `session` | SESSION_CREATED, SESSION_DESTROYED, JOIN |
| `handle` | HANDLE_CREATED, HANDLE_DETACH, RESOURCE_CLEANUP |
| `keepalive` | KEEPALIVE |
| `webrtc` | PUBLISH, WEBRTC_UP, ICE_STATE |
| `disconnect` | ICE_STATE, WS_CLOSED, RESOURCE_CLEANUP |
| `rtcp` | RTCP, NACK |
| `all` | 全部（預設） |

## 執行測試

```bash
# 執行前需先將真實 log 片段複製到 tests/fixtures/
python -m pytest tests/
```

> 測試 fixture 不包含在 repo 中。請從 `logs/server-logs/` 手動複製相關片段到 `tests/fixtures/` 本地目錄。
