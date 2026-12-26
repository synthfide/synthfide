# The key that reads the space code / 读取空间代码的钥匙

Automatic deploys read synthfide/synthfide-space with the secret `SPACE_READ_TOKEN`. It lasts at most 366 days. A check every day opens an issue a month before the last day.
自动部署用 `SPACE_READ_TOKEN` 读取 synthfide/synthfide-space，最长有效 366 天。每天自动检查，到期前一个月会开一条 issue 提醒。

1. [Make a new key / 新建一把](https://github.com/settings/personal-access-tokens/new?name=synthfide-space-read&target_name=synthfide&expires_in=366&contents=read): Only select repositories → synthfide-space → Generate token, then copy it. / 选 Only select repositories，勾上 synthfide-space，生成后复制。
2. [Open SPACE_READ_TOKEN / 打开这条设置](https://github.com/synthfide/synthfide/settings/secrets/actions/SPACE_READ_TOKEN), paste it and save. / 粘贴后保存。
3. [Run the check / 运行一次检查](https://github.com/synthfide/synthfide/actions/workflows/space-key.yml): Run workflow. Green means done. / 点 Run workflow，变绿就好了。
