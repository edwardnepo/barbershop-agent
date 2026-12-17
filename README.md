# סוכן AI + דף ניהול למספרה

מספרה עם ספר אחד. סוכן צ'אט שמבצע שתי פעולות: בדיקת זמינות וקביעת תור, ודף
ניהול שמציג מה הסוכן עשה.

## סרטון הסבר:
https://drive.google.com/file/d/1TEKO__0CiMyiBH7f7LkegSRl9_YKcL6q/view?usp=sharing

## הרצה מאפס

דורש Python 3.9 ומעלה.

1. הורידו (clone) את המאגר והיכנסו לתיקייה שלו:

   ```bash
   git clone https://github.com/edwardnepo/barbershop-agent.git
   cd barbershop-agent
   ```

2. צרו סביבה וירטואלית והפעילו אותה:

   **Mac / Linux**

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

   **Windows (PowerShell)**

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

3. התקינו את התלויות:

   ```bash
   pip install -r requirements.txt
   ```

4. העתיקו את `.env.example` ל-`.env`:

   **Mac / Linux**

   ```bash
   cp .env.example .env
   ```

   **Windows**

   ```powershell
   copy .env.example .env
   ```

5. קבלו מפתח חינמי ב-https://aistudio.google.com/apikey והדביקו אותו בתוך
   `.env` בתור `LLM_API_KEY` (הקובץ לא נשמר ב-git).
   נבדק עם Gemini. לספק אחר משנים את `LLM_BASE_URL` ו-`LLM_MODEL` (לא נבדק).

6. הריצו את השרת:

   ```bash
   uvicorn app:app
   ```

7. פתחו בדפדפן:
   - צ'אט: http://127.0.0.1:8000/
   - ניהול: http://127.0.0.1:8000/admin.html

## מבנה

- `app.py` — נתיבי FastAPI (`/api/chat`, `/api/activity`) והגשת הקבצים הסטטיים.
- `agent.py` — לולאת ה-LLM: system prompt, הגדרות הכלים, הרצתם ורישום הפעולות.
- `business.py` — כללי העסק: שעות פעילות, שעות פנויות, שתי הפעולות עצמן.
- `db.py` — חיבור SQLite, סכמה, זריעת נתונים, שאילתות.
- `static/index.html` — חלון הצ'אט.
- `static/admin.html` — דף הניהול: 3 מדדים וטבלת פעילות.
- `requirements.txt`, `.env.example` — תלויות והגדרות סביבה.
- `barbershop.db` — נוצר אוטומטית בהרצה הראשונה, לא נשמר ב-git.

## החלטות

- **פנייה** = הודעת לקוח אחת (`turn_id` אחד), גם אם במהלכה נקראו כמה כלים.
- **הושלם** = פעולה עסקית שבוצעה בפועל (כולל בדיקת זמינות שהחזירה "אין שעות
  פנויות" — זו תוצאה תקינה, לא כישלון).
- **כישלון** = בקשה לשעה ספציפית שלא ניתן לספק (תפוסה, כבר עברה, יום סגור,
  מחוץ לשעות הפעילות) או שגיאת מערכת. הסטטוס תמיד נקבע מתוצאת הפונקציה
  ב-Python, לא מניסוח המודל.
- פרט חסר (למשל שם שלא נמסר) אינו כישלון — הסוכן פשוט שואל עליו, ואין רישום
  של פעולה שנכשלה.
- 3 תורים לדוגמה נוצרים אוטומטית ביום הפתוח הקרוב, בהרצה הראשונה בלבד.

## מה לא הספקתי

כל דרישות המשימה מומשו.

## כלי AI בפיתוח

Claude Code לכתיבת הקוד, Claude לתכנון ולסקירה.

## שעות עבודה בפועל

כ-4 שעות.

## צילומי מסך

**הצ'אט — תרחיש מרכזי וטיפול במקרה חריג (שעה תפוסה):**

![צ'אט](screenshots/chat.png)

**דף הניהול — מדדים, טבלת פעילות, ופירוט שורה שכשלה:**

![ניהול](screenshots/admin.png)
