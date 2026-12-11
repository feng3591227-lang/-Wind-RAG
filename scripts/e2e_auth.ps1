$ErrorActionPreference = 'Stop'
$p = Start-Process -FilePath ".\.venv\Scripts\python.exe" -ArgumentList "-m","uvicorn","app.main:app","--port","8011" -PassThru -WindowStyle Hidden
Start-Sleep 10
try {
  "health: " + (Invoke-WebRequest http://127.0.0.1:8011/health -UseBasicParsing).StatusCode
  "login-page: " + (Invoke-WebRequest http://127.0.0.1:8011/login -UseBasicParsing).StatusCode

  $email = "e2e_" + [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() + "@example.com"
  $reg = Invoke-RestMethod -Uri http://127.0.0.1:8011/api/auth/register -Method Post -ContentType "application/json" -Body (@{email=$email; password="password123"; display_name="端到端"} | ConvertTo-Json)
  "register: user=" + $reg.user.display_name

  $headers = @{ Authorization = "Bearer " + $reg.token }
  "profile: " + (Invoke-RestMethod -Uri http://127.0.0.1:8011/api/auth/profile -Headers $headers).email
  "kbs: " + (Invoke-RestMethod -Uri http://127.0.0.1:8011/api/kb -Headers $headers).Count

  try {
    Invoke-WebRequest http://127.0.0.1:8011/api/kb -UseBasicParsing | Out-Null
    "unauth: FAIL"
  } catch {
    "unauth: " + [int]$_.Exception.Response.StatusCode
  }

  $login = Invoke-RestMethod -Uri http://127.0.0.1:8011/api/auth/login -Method Post -ContentType "application/json" -Body (@{email=$email; password="password123"} | ConvertTo-Json)
  "login: ok=" + [bool]$login.token
  "E2E-EMAIL=" + $email
} finally {
  Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
}
