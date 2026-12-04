# 研究书桌 · 满语无监督语音翻译

一个纯静态的个人文献站，每天自动从 DBLP 抓取新发表的论文。不依赖 Claude，不需要服务器。

## 文件说明

| 文件 | 作用 |
| --- | --- |
| `index.html` | 网站本体，读取 `data/papers.json` 显示 |
| `data/papers.json` | 文献数据，初始 31 篇，之后由脚本追加 |
| `scripts/fetch_papers.py` | 抓取脚本，只用 Python 标准库 |
| `.github/workflows/update.yml` | 每天北京时间 09:00 自动运行并发布 |

## 部署到 GitHub（约 5 分钟）

1. 在 GitHub 新建一个仓库，例如 `manchu-desk`。
2. 把本文件夹里的所有文件上传到仓库的 `main` 分支。注意 `.github` 是隐藏文件夹，别漏掉。
3. 打开仓库的 **Settings → Pages**，把 **Source** 选为 **GitHub Actions**。
4. 打开 **Actions** 页面，选择“每日更新文献并发布”，点 **Run workflow**，等它跑完。
5. 站点地址是 `https://你的用户名.github.io/manchu-desk/`。之后每天自动更新。

## 在本机运行和预览

```bash
python3 scripts/fetch_papers.py      # 抓取一次
python3 -m http.server 8000          # 然后打开 http://localhost:8000
```

直接双击打开 `index.html` 读不到数据，因为浏览器会拦截本地文件的 fetch，请用上面的命令起一个本地服务。

## 自定义

- 检索主题：改 `scripts/fetch_papers.py` 里的 `KEYWORDS`。
- 收录的会议和期刊：改 `VENUES`，按 DBLP 的 venue 名称写正则。
- 回溯年份：环境变量 `YEARS_BACK=1` 会同时抓去年。首次运行建议保持默认，只抓今年。
- 经典文献：在 `papers.json` 里把某条的第 7 个字段改成 `1`，它会出现在“经典案例”页。

## 关于“只要正式版”

脚本只接收 DBLP 中类型为会议论文或期刊论文、且场所在白名单内的条目，`CoRR`（arXiv）一律排除。自动抓到的条目要点是占位文字，建议读过后再手动补充。

## 关于隐私

- GitHub Pages 的站点地址任何知道链接的人都能打开，免费账号无法设为私有。页面已加 `noindex`，不会被搜索引擎收录。
- 站点上只有公开的论文信息。你的收藏和 DDL 保存在你自己的浏览器本地，不会上传。
- 如果需要真正私有，可以改用 Cloudflare Pages 加 Cloudflare Access，或者只在本机运行。
