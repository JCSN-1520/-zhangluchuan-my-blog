---
title: "Pikachu 靶场实战：水平越权的测试、成因与修复"
date: 2026-12-05
draft: false
description: "按皮卡丘靶场验收要求，选择水平越权模块完成测试、代码成因分析和修复后复测。"
tags:
  - 信息安全
  - Pikachu
  - 越权
  - Web安全
  - 靶场
categories:
  - 信息安全
---

## 一、验收要求与选题

皮卡丘靶场的验收规则是：从靶场中选择自己做得最好的一关，完成测试、分析成因，并给出修复建议。

我选择的是“越权 -> 水平越权（Over Permission）”。原因有三个：

1. 输入点非常清晰，只涉及一个 URL 参数；
2. 漏洞成因典型，属于“只认证、不授权”的对象级权限缺失；
3. 修复可以直接落到服务端代码，而且能通过复测验证。

本次实验只在本人本机搭建的 Pikachu 靶场中进行，不对任何真实网站做越权测试。

## 二、实验环境

Pikachu 使用 Docker 在本机运行，只绑定回环地址：

```bash
docker run --rm --name pikachu-lab -p 127.0.0.1:8080:80 <pikachu镜像>
```

浏览器访问 `http://127.0.0.1:8080/`，按页面提示完成数据库初始化。越权模块使用课件中的示例账号 `lili` 和 `lucy`，密码以靶场页面提示为准。

**截图 A：** Pikachu 首页和越权模块入口。

## 三、测试过程

1. 使用 `lucy` 登录，进入“越权 -> 水平越权”模块。
2. 点击“查看个人信息”，观察浏览器地址栏，URL 类似：

```text
http://127.0.0.1:8080/vul/overpermission/op1/op1_mem.php?username=lucy
```

3. 保持当前登录状态，把 `username` 的值改成 `lili`：

```text
http://127.0.0.1:8080/vul/overpermission/op1/op1_mem.php?username=lili
```

4. 回车后，如果页面直接返回 `lili` 的个人信息，而不是提示无权限，就说明水平越权成立。
5. 为了确认请求和响应，可以用 Burp Suite 拦截这次请求，记录请求方法、参数和响应内容。

**截图 B：** `lucy` 登录后查看本人信息。

**截图 C：** 修改 `username` 后返回 `lili` 的信息。

**截图 D：** Burp Suite 中拦截到的请求与响应。

> 测试时只修改自己靶场中的参数。对于真实系统，必须事先获得明确授权。

## 四、代码分析

课件给出的漏洞文件位置是：

```text
vul/overpermission/op1/op1_mem.php
```

问题代码的思路大致如下：

```php
$username = $_GET['username'];
$sql = "select * from users where username = '$username'";
$result = mysqli_query($link, $sql);
```

这段代码的问题不在 SQL 语法，而在授权逻辑：

- 它直接把客户端传入的 `username` 当作查询条件；
- 没有从 Session 中取出当前登录用户；
- 没有校验“当前用户是否有权查看这个对象”。

也就是说，登录成功只证明了“你是谁”，但代码没有继续判断“你能不能看这条数据”。攻击者只要修改 URL 参数，就能横向访问同权限用户的数据。

## 五、成因分析

水平越权的本质是**对象级授权缺失**，常见原因包括：

1. **只认证、不授权**：系统验证了登录状态，却没有验证资源归属；
2. **信任客户端参数**：把 URL、表单中的用户标识当成可信身份；
3. **缺少统一的权限校验**：每个接口各自处理，容易漏掉；
4. **返回数据过多**：接口直接按参数返回完整用户信息，没有做字段和对象过滤。

它和垂直越权的区别是：

| 类型 | 含义 | 例子 |
| --- | --- | --- |
| 水平越权 | 同权限用户之间互相访问数据 | 同学 A 查看同学 B 的成绩 |
| 垂直越权 | 低权限用户访问高权限功能 | 普通用户进入管理员后台 |

## 六、修复方案

### 方案一：身份只从服务端取

最直接的做法是忽略客户端传入的用户名，始终使用 Session 中的当前用户：

```php
session_start();

$current = $_SESSION['username'] ?? '';

$sql = "select * from users where username = ?";
$stmt = mysqli_prepare($link, $sql);
mysqli_stmt_bind_param($stmt, 's', $current);
mysqli_stmt_execute($stmt);
```

这样即使攻击者修改 URL 参数，查询条件仍然是当前登录用户，水平越权就失效了。

### 方案二：保留参数，但强制校验归属

如果业务确实需要按用户名查询，就必须在服务端校验：

```php
session_start();

$current = $_SESSION['username'] ?? '';
$requested = $_GET['username'] ?? '';

if ($requested !== $current) {
    http_response_code(403);
    exit('Forbidden');
}
```

除了这两处修改，还建议：

- 把授权校验抽成统一中间件，避免每个接口重复实现；
- 对订单、成绩、文件等对象增加“归属用户”字段，并在查询时带上归属条件；
- 参数化查询解决 SQL 注入，但不能替代授权校验；
- 记录越权尝试日志，对异常访问做告警。

## 七、修复后复测

修改代码后，重新用 `lucy` 登录，再次把 `username` 改成 `lili`：

- 预期结果一：返回 `403 Forbidden`；
- 预期结果二：页面只显示 `lucy` 本人的信息。

用 Burp Suite 重放修改后的请求，确认拦截发生在服务端，而不是只在前端隐藏了入口。

**截图 E：** 修复后复测结果。

## 八、测试记录

| 项目 | 实际记录 |
| --- | --- |
| 测试日期与时区 | 待填写 |
| Pikachu 来源与版本 | 待填写 |
| 测试账号 | 待填写（不要公开真实密码） |
| 修改前 URL | 待填写 |
| 修改后 URL | 待填写 |
| 修改前响应 | 待填写 |
| 修复后响应 | 待填写 |

## 九、小结

水平越权看起来只是“改一个参数”，但它暴露的是授权设计问题。只要服务端没有把“当前身份”和“目标资源”绑定起来，攻击者就可以通过修改参数访问他人的数据。

这次实验让我更清楚地理解了认证和授权的区别：登录成功不等于可以访问任意对象。修复时也不能只靠前端隐藏按钮，必须在服务端做对象级权限校验，并通过复测证明修复有效。

## 参考资料

- [Pikachu 官方仓库](https://github.com/zhuifengshaonianhanlu/pikachu)
- [OWASP Top 10：Broken Access Control](https://owasp.org/Top10/A01_2021-Broken_Access_Control/)
- [OWASP：Insecure Direct Object References](https://owasp.org/www-community/vulnerabilities/Insecure_Direct_Object_Reference_Prevention_Cheat_Sheet)
