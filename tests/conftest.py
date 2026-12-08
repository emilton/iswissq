import os
import tempfile

_data = tempfile.TemporaryDirectory(prefix="iswissq-tests-")
os.environ["ISWISSQ_DATA"] = _data.name
os.environ["ISWISSQ_EXPORTS"] = _data.name + "/print-folder"
os.environ.pop("OPENAI_API_KEY", None)
os.environ.pop("ISWISSQ_LOCAL_AI_URL", None)

os.environ["ISWISSQ_ALLOWED_HOSTS"] = "testserver,iswissq,localhost,127.0.0.1"
os.environ["ISWISSQ_STUDIO_URL"] = "https://iswissq.example.test"
os.environ["ISWISSQ_PUBLIC_URL"] = "https://downloads.example.test"
os.environ["ISWISSQ_PUBLIC_HOST"] = "testserver,downloads.example.test"
from iswissq.auth import password_hash
os.environ["ISWISSQ_PASSWORD_HASH"] = password_hash("local-test-password")
