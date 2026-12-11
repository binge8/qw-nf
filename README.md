# qw-nf

![stars](https://img.shields.io/github/stars/binge8/qw-nf?style=flat-square&color=deep%20green)
![used-by](https://img.shields.io/endpoint?url=https://dependents.info/binge8/qw-nf/shields.json&style=flat-square&color=blue)

跨仓库复用的企业微信通知 **GitHub 复合动作（Composite Action）**。**公开仓库**

## 运行方式

```yaml
- name: 推送通知
  if: ${{ always() }}
  uses: binge8/qw-nf@v1
  with:
    status: ${{ env.STATUS }}        # 必填，通知正文状态文本
    title: 可选标题                    # 选填，通知头部标题
    corp-id: ${{ secrets.CORP_ID }}
    corp-secret: ${{ secrets.CORP_SECRET }}
    agent-id: ${{ secrets.AGENT_ID }}
    proxy-url: ${{ secrets.PROXY_URL }}
    proxy-token: ${{ secrets.PROXY_TOKEN }}
```

### 入参（inputs）

| 入参 | 必填 | 说明 |
|------|:---:|------|
| `status` | 是 | 通知正文状态（成功/失败等多行文本） |
| `title` | 否 | 通知头部标题 |
| `corp-id` | 否 | 企业微信 CorpID |
| `corp-secret` | 否 | 企业微信应用 Secret |
| `agent-id` | 否 | 企业微信应用 AgentId |
| `proxy-url` | 否 | 代理地址（可选） |
| `proxy-token` | 否 | 代理鉴权（可选） |

> 复合动作读不到 `secrets` 上下文：企业微信凭据不能在动作内部直接用 `secrets.*` 引用，必须由调用方在 `with:` 里作为 `inputs` 显式传入，动作内部再经 `inputs.*` 使用。
