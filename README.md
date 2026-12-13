# AI 多赛道选题工作台

面向普通上班族的 AI 教程选题分析，包含案例、频道拆解、观众需求和 10 个可拍选题。

- [在线工作台](https://qyysky.github.io/ai-office-topics/)
- [完整分析报告](REPORT.md)
- [结构化选题](topics.json)

采集日期：2026-12-13。27 次免费调用，费用 $0。海外平台抽样，累计播放不代表当前热度；详细边界见报告。

## 每日自动更新

GitHub Actions 每天 UTC 01:00（北京时间 09:00）运行，也可在 Actions → Daily topic refresh → Run workflow 手动触发。不需要本机开机；GitHub 的定时触发可能延迟。

- `MONID_API_KEY` 存于仓库 Actions Secret，不进入代码或网站。
- 固定 Monid CLI 0.2.0；每次调用前检查价格为零；全站每次最多 32 个数据调用，正常约 24 次。
- 四赛道每天分别采集 2 组 YouTube 搜索、1 组轮换 TikTok 搜索、1 组 Reddit 搜索、1 组评论及对应频道近期视频。单赛道核心数据失败时保留其旧快照并标注；首次采集失败或全站失败时不发布。
- 使用关键词筛选和预设编辑角度匹配，每赛道生成最多 10 个有样本来源的选题；不是每日模型深度分析，不使用付费模型。
- `status.json` 分赛道记录最近成功时间、是否本次更新及样本量。原始响应仅留在临时 runner，不上传；成功结果提交回 main 后直接部署 Pages。
- 初次人工分析保留在 [历史页面](archive/2026-12-13.html) 与 [历史报告](archive/2026-12-13.md)。
- 累计播放、搜索相关性与关键词命中都有偏差；应人工复核来源。任何推广中的功能、价格和效果承诺均未自动验证。

本仓库为公开仓库，使用标准 GitHub 托管 runner；数据流程不主动充值或购买服务。

## 本地预览

在本目录执行 `python3 -m http.server 8000`，然后打开 http://localhost:8000 。

## 来源

工作台模板来自 [viral-topic-distill](https://github.com/lonely-dance-lab/viral-topic-distill)，保留其 MIT 许可。公开内容来源链接列于工作台和报告。

## 手机网页应用

手机浏览器直接打开网站即可使用。iPhone 用 Safari → 分享 → 添加到主屏幕，并保持“作为网页 App 打开”开启（如有）；Android 用 Chrome 菜单 → 添加到主屏幕 → 安装。

网站提供 PWA manifest、主屏幕图标、独立窗口与离线缓存。首次联网成功加载后可以离线查看已保存数据，外部来源链接仍需联网。刷新按钮加载最新成功发布的快照，不触发后台采集。

`Deploy app updates` 发布界面变更，不调用 Monid；`Daily topic refresh` 每日更新数据并保留 PWA 文件。

## 四个赛道

页面顶部“选择赛道”可切换 AI 办公提效、AI 视频与自媒体、AI 绘画与设计、AI 编程与自动化。每类单独展示案例、频道、评论和规则生成的选题，不混排不同平台的播放量。关键词与编辑角度配置在 `scripts/tracks.json`。手机应用保留相同切换能力；离线数据可能较旧，以页面时间为准。
