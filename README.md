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
    file-path: ${{ github.workspace }}/error.log  # 选填，随文本发送的附件路径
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
| `file-path` | 否 | 随文本一起发送的本地文件路径；为空或文件不存在时自动跳过，不影响文本通知 |

> 复合动作读不到 `secrets` 上下文：企业微信凭据不能在动作内部直接用 `secrets.*` 引用，必须由调用方在 `with:` 里作为 `inputs` 显式传入，动作内部再经 `inputs.*` 使用。
>
> `proxy-url`/`proxy-token` 可留空：未配置代理时直接请求企业微信官方接口 `https://qyapi.weixin.qq.com`；配置了代理则经自建转发代理发送（`proxy-token` 作为 `X-Proxy-Token` 头，可按代理鉴权要求决定是否填写）。

## 发送文件附件

传入 `file-path` 后，会在文本消息之后再发送一条企业微信文件消息：

- 普通文件大小不超过企业微信临时素材限制 **20MB**；
- 路径为空或文件不存在时自动跳过，文本通知照常发送；
- 发送流程为先调用 `media/upload` 上传文件换取 `media_id`，再调用 `message/send` 发送 `file` 类型消息；
- 若使用自建转发代理，需放行 `/cgi-bin/media/upload`，并放宽请求体大小与上传超时。例如 nginx 侧：

```nginx
client_max_body_size 20m;
proxy_read_timeout 120s;
```

附件通常由调用方在前面的步骤生成，例如编译失败时截取错误日志：

```yaml
- name: 生成错误日志文件
  if: ${{ failure() }}
  run: tail -n 200 build.log > "$GITHUB_WORKSPACE/error.log"

- name: 推送通知
  if: ${{ always() }}
  uses: binge8/qw-nf@v1
  with:
    status: ${{ env.STATUS }}
    corp-id: ${{ secrets.CORP_ID }}
    corp-secret: ${{ secrets.CORP_SECRET }}
    agent-id: ${{ secrets.AGENT_ID }}
    proxy-url: ${{ secrets.PROXY_URL }}
    proxy-token: ${{ secrets.PROXY_TOKEN }}
    file-path: ${{ github.workspace }}/error.log
```
