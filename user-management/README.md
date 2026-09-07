# 用户管理页面（JS）

这是一个纯前端的用户管理示例页面，支持：

- 新增用户（姓名、手机号、邮箱）
- 关键词查询（按姓名/手机号/邮箱）
- 本地持久化（`localStorage`）

## 文件说明

- `index.html`：页面结构
- `style.css`：页面样式
- `userStore.js`：用户数据存储和查询逻辑
- `app.js`：页面交互逻辑
- `test-userStore.js`：Windows Script Host 下的简单测试脚本

## 快速运行

1. 用浏览器直接打开 `index.html`。
2. 或在该目录启动静态服务后访问页面。

## 运行测试（Windows）

在 PowerShell 中进入目录后执行：

```powershell
cscript //nologo .\test-userStore.js
```

输出 `PASS: userStore tests completed successfully.` 表示通过。

