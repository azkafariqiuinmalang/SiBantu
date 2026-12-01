"""Entry point Vercel: aplikasi Flask SiBantu dari factory create_app.

Di Vercel, SECRET_KEY dan SUPABASE_DB_URL wajib diisi pada Environment Variables proyek.
Lihat bagian "Deploy ke Vercel" di README.md.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app  # noqa: E402

app = create_app()
