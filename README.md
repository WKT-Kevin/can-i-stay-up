# 今晚能熬吗？

每天看一次今晚的球，算出看完每场到起床最多还剩多久。支持英超、西甲、德甲、意甲、法甲和欧冠。运行时不调用大模型。

## 本地预览

需要 Python 3.9+、curl 和系统时区数据。复制 .env.example 为 .env，填入从 https://www.football-data.org/client/register 申请的个人 Token。保持每个密钥单独一行。已有配置可用 --env 指定路径。

```sh
python3 -m unittest -v
python3 monitor.py
```

预览不推送、不写状态。要实际发送，添加 Server酱 Turbo 的 SERVERCHAN_SENDKEY（SCT 开头，https://sct.ftqq.com/ ），运行 `python3 monitor.py --send`。每次最多发送一条汇总，接口确认接收后才写 state.json。请勿上传 .env。仓库中的 config.json 及手动预览日志可能公开你的偏好。

## 配置 config.json

- teams 为空时显示全部。填入 ["LIV","ARS"] 可筛选利物浦和阿森纳。支持 API 球队 ID、英文名称、短名和三字码，忽略大小写，重名建议用 ID。
- wake_up 为次日北京时间，休息日也按此时间算。min_sleep_hours 是个人目标。
- match_minutes 默认为 120，含中场和预计补时。加时、点球和入睡时间未计入。各场独立估算，重叠场次不合并。
- overrides 可写成 {"2026-12-27":"work","2026-12-28":"off"}，优先于 holiday-cn 和周末规则。日历不可用时标明未知。

## GitHub Actions

把本目录内容放在仓库根目录，保留 .github 及初始 state.json。到 Settings → Secrets and variables → Actions 添加 FOOTBALL_DATA_TOKEN 和 SERVERCHAN_SENDKEY 两个仓库密钥。仅在可信仓库使用。允许工作流写入默认分支，以便提交发送摘要。

到 Actions → Tonight → Run workflow，默认只预览，勾选 Send 才会手动发送。定时任务北京时间 17:17、21:17 自动发送，实际执行可能延迟。若限制推送默认分支，状态提交可能失败并导致重复通知。

每天取北京时间当日中午到次日中午尚未开球的 TIMED 比赛。首次发送后只报新增及变动。已提醒场次若仍在查询结果中且标为延期、取消或待定，会发送更正。移出查询范围、比赛从接口消失或最后一次检查后变动可能漏报。次日重置去重范围。接口请求失败会让任务报错。发送失败后在下次运行时重新检查仍符合条件的比赛。

## 数据与许可

Football data provided by the Football-Data.org API

- https://www.football-data.org/about 使用者自行申请密钥，遵守数据条款，代码许可不覆盖第三方数据。
- https://github.com/NateScarlet/holiday-cn 中国调休日历

球队筛选也支持 teams.json 中的中文名，例如 ["利物浦","曼城"]。未收录球队沿用接口名称。微信标题汇总本次场数，详情按睡眠目标分组，凌晨场标注次日。
