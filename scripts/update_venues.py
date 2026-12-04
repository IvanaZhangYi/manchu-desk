name: 每日更新文献并发布

on:
  schedule:
    - cron: "0 1 * * *"   # 每天 UTC 01:00，即北京时间 09:00
  workflow_dispatch:       # 允许在 Actions 页面手动运行
  push:
    branches: [main]

permissions:
  contents: write
  pages: write
  id-token: write

concurrency:
  group: pages
  cancel-in-progress: false

jobs:
  update-and-deploy:
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: 抓取新论文
        continue-on-error: true   # 抓取失败也照常发布现有内容
        env:
          OPENALEX_API_KEY: ${{ secrets.OPENALEX_API_KEY }}
        run: python scripts/fetch_papers.py

      - name: 同步投稿信息
        continue-on-error: true
        run: |
          pip install pyyaml
          python scripts/update_venues.py

      - name: 提交数据变化
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add data/papers.json data/venues.json
          git diff --cached --quiet || (git commit -m "chore: update papers $(date -u +%F)" && git push)

      - name: 准备发布目录
        run: |
          mkdir _site
          cp index.html _site/
          cp -r data _site/

      - uses: actions/configure-pages@v5
      - uses: actions/upload-pages-artifact@v3
        with:
          path: _site
      - id: deployment
        uses: actions/deploy-pages@v4
