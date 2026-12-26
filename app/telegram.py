"""Optional Telegram connector. No credentials are required for normal site operation."""
import os
def telegram_status():
 ready=bool(os.getenv("TELEGRAM_API_ID") and os.getenv("TELEGRAM_API_HASH") and os.getenv("TELEGRAM_SESSION"))
 return {"connected":ready,"channels":[x.strip() for x in os.getenv("TELEGRAM_CHANNELS","").split(",") if x.strip()],"message":"يتطلب ربط حساب تيليجرام وصلاحية الوصول للقنوات" if not ready else "بيانات الاتصال موجودة؛ يلزم تشغيل موصل الجمع"}
