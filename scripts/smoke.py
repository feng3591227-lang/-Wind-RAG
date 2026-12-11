import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("DATABASE_URL", "sqlite:///./smoke.db")
db_file = Path("smoke.db")
if db_file.exists():
    db_file.unlink()

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.rag.parser import parse_document  # noqa: E402

client = TestClient(app)
assert client.get("/health").json()["status"] == "ok"

# ---- 认证 ----
assert client.get("/api/kb").status_code == 401  # 未登录被拦截

r = client.post(
    "/api/auth/register",
    json={"email": "tester@example.com", "password": "password123", "display_name": "测试员"},
)
assert r.status_code == 200, r.text
token = r.json()["token"]
user = r.json()["user"]
assert user["display_name"] == "测试员"
auth = {"Authorization": f"Bearer {token}"}

assert client.post(
    "/api/auth/register",
    json={"email": "tester@example.com", "password": "password123", "display_name": "重复"},
).status_code == 409

profile = client.get("/api/auth/profile", headers=auth)
assert profile.status_code == 200
assert profile.json()["email"] == "tester@example.com"

# 改昵称 + 改密码
r = client.put(
    "/api/auth/profile",
    headers=auth,
    json={"display_name": "改名后", "password": "newpassword1"},
)
assert r.status_code == 200 and r.json()["display_name"] == "改名后"

r = client.post(
    "/api/auth/login",
    json={"email": "tester@example.com", "password": "newpassword1"},
)
assert r.status_code == 200
token = r.json()["token"]
auth = {"Authorization": f"Bearer {token}"}

# ---- 知识库 / 文档 ----
r = client.post("/api/kb", headers=auth, json={"name": "冒烟测试库", "description": "demo"})
assert r.status_code == 200, r.text
kb_id = r.json()["id"]

kbs = client.get("/api/kb", headers=auth).json()
assert kbs[0]["doc_count"] == 0
assert client.get(f"/api/chat/sessions?kb_id={kb_id}", headers=auth).json() == []

for name in ("a.txt", "b.md"):
    content = ("这是 %s 的测试内容。" % name) * 40
    r = client.post(
        f"/api/kb/{kb_id}/documents",
        headers=auth,
        files={"file": (name, content.encode("utf-8"), "text/plain")},
    )
    assert r.status_code == 200, r.text

assert len(client.get(f"/api/kb/{kb_id}/documents", headers=auth).json()) == 2

# ---- 解析器 ----
tmp = Path(tempfile.mkdtemp())
(tmp / "t.txt").write_text("hello 文本", encoding="utf-8")
(tmp / "t.md").write_text("# 标题\n正文", encoding="utf-8")
assert "hello" in parse_document(tmp / "t.txt")
assert "标题" in parse_document(tmp / "t.md")

import openpyxl  # noqa: E402

wb = openpyxl.Workbook()
ws = wb.active
ws.append(["姓名", "年龄"])
ws.append(["张三", 18])
wb.save(tmp / "t.xlsx")
assert "张三" in parse_document(tmp / "t.xlsx")

from docx import Document  # noqa: E402

d = Document()
d.add_paragraph("这是 Word 段落")
d.save(str(tmp / "t.docx"))
assert "Word 段落" in parse_document(tmp / "t.docx")

# ---- 删除 + 登出 ----
client.delete(f"/api/kb/{kb_id}", headers=auth)
assert client.get("/api/kb", headers=auth).json() == []

assert client.post("/api/auth/logout", headers=auth).status_code == 200
assert client.get("/api/kb", headers=auth).status_code == 401
print("SMOKE OK")
