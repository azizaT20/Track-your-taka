from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi.responses import FileResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime, timedelta
from dotenv import load_dotenv
import mysql.connector
from mysql.connector import pooling
from fastapi import FastAPI, Form, Cookie, HTTPException
import os
import json
load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY", "change-this-in-production")
ALGORITHM = "HS256"
TOKEN_EXPIRE_MINUTES = 60 * 24

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")

db_pool = pooling.MySQLConnectionPool(
    pool_name="taka_pool",
    pool_size=10,
    host="localhost",
    user="root",
    password=os.getenv("DB_PASSWORD"),
    database="trackyourtaka"
)

def get_db():
    """Borrow a connection + buffered cursor from the pool.
    Caller MUST close both in a finally block (see routes below)."""
    conn = db_pool.get_connection()
    cursor = conn.cursor(buffered=True)
    return conn, cursor

# ── JWT helpers ────────────────────────────────────────────────
def create_token(user_id: int, username: str):
    data = {
        "user_id": user_id,
        "username": username,
        "exp": datetime.utcnow() + timedelta(minutes=TOKEN_EXPIRE_MINUTES)
    }
    return jwt.encode(data, SECRET_KEY, algorithm=ALGORITHM)

def get_current_user(token: str):
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None

def auth_check(token: str):
    if not token:
        return None
    return get_current_user(token)

def has_finance_setup(user_id: int) -> bool:
    """Returns True if this user already completed finance setup."""
    conn, cursor = get_db()
    try:
        cursor.execute(
            "SELECT id FROM finance_setup WHERE user_id=%s LIMIT 1",
            (user_id,)
        )
        return cursor.fetchone() is not None
    finally:
        cursor.close()
        conn.close()

# ── Public routes ──────────────────────────────────────────────
@app.get("/")
def root():
    return FileResponse("static/home.html")

@app.get("/signup")
def get_signup():
    response = FileResponse("static/signup.html")
    response.delete_cookie("token")
    return response

@app.post("/signup")
def post_signup(
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    cp: str = Form(...)
):
    if password != cp:
        return RedirectResponse(url="/signup?error=password", status_code=303)

    hashed_password = pwd_context.hash(password)
    conn, cursor = get_db()
    try:
        cursor.execute(
            "INSERT INTO users (username, email, password) VALUES (%s, %s, %s)",
            (name, email, hashed_password)
        )
        conn.commit()
        return RedirectResponse(url="/login?success=1", status_code=303)
    except mysql.connector.IntegrityError:
        return RedirectResponse(url="/signup?error=email", status_code=303)
    finally:
        cursor.close()
        conn.close()

@app.get("/login")
def get_login():
    response = FileResponse("static/login.html")
    response.delete_cookie("token")
    return response

@app.post("/login")
def post_login(
    email: str = Form(...),
    password: str = Form(...)
):
    conn, cursor = get_db()
    try:
        cursor.execute("SELECT id, username, password FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()
    finally:
        cursor.close()
        conn.close()

    if user and pwd_context.verify(password, user[2]):
        token = create_token(user_id=user[0], username=user[1])

        if has_finance_setup(user[0]):
            response = RedirectResponse(url="/dashboard", status_code=303)
        else:
            response = RedirectResponse(url="/finances", status_code=303)

        response.set_cookie(key="token", value=token, httponly=True, max_age=60*60*24)
        return response

    return RedirectResponse(url="/login?error=1", status_code=303)

@app.get("/me")
def get_me(token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user:
        return {"username": None, "logged_in": False, "setup_done": False}
    setup_done = has_finance_setup(user["user_id"])
    return {"username": user["username"], "logged_in": True, "setup_done": setup_done}

@app.get("/logout")
def logout():
    response = RedirectResponse(url="/", status_code=303)
    response.delete_cookie("token")
    return response

# ── Protected helper ───────────────────────────────────────────
def protected(token, filename):
    if not auth_check(token):
        return RedirectResponse(url="/login", status_code=303)
    return FileResponse(f"static/{filename}")

# ── Finance setup routes — GATED: redirect if already set up ──
@app.get("/finances")
def finances(token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if has_finance_setup(user["user_id"]):
        return RedirectResponse(url="/finances_edit", status_code=303)
    return FileResponse("static/finances.html")

@app.get("/finances2")
def finances2(token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if has_finance_setup(user["user_id"]):
        return RedirectResponse(url="/finances_edit", status_code=303)
    return FileResponse("static/finances2.html")

@app.get("/finances3")
def finances3(token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if has_finance_setup(user["user_id"]):
        return RedirectResponse(url="/finances_edit", status_code=303)
    return FileResponse("static/finances3.html")

# ── Finance edit route — only for users who HAVE set up ───────
@app.get("/finances_edit")
def finances_edit(token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_finance_setup(user["user_id"]):
        return RedirectResponse(url="/finances", status_code=303)
    return FileResponse("static/finances_edit.html")

# ── GET current finance data — only for logged-in user ────────
@app.get("/my_finances")
def my_finances(token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user:
        raise HTTPException(status_code=401, detail="Not logged in")

    user_id = user["user_id"]
    conn, cursor = get_db()
    try:
        cursor.execute("""
            SELECT currency, income, liabilities, debt, note
            FROM finance_setup
            WHERE user_id=%s
            ORDER BY id DESC LIMIT 1
        """, (user_id,))
        row = cursor.fetchone()
        if not row:
            return {"setup_done": False}

        cursor.execute(
            "SELECT id, account_name, balance FROM accounts WHERE user_id=%s",
            (user_id,)
        )
        accounts = [
            {"id": r[0], "name": r[1], "balance": float(r[2])}
            for r in cursor.fetchall()
        ]

        return {
            "setup_done": True,
            "currency":    row[0],
            "income":      float(row[1]) if row[1] else 0,
            "liabilities": float(row[2]) if row[2] else 0,
            "debt":        float(row[3]) if row[3] else 0,
            "note":        row[4] or "",
            "accounts":    accounts
        }
    finally:
        cursor.close()
        conn.close()

# ── GET user's accounts only — for add_expense dropdown ───────
@app.get("/my_accounts")
def get_my_accounts(token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user:
        raise HTTPException(status_code=401, detail="Not logged in")

    conn, cursor = get_db()
    try:
        cursor.execute(
            "SELECT account_name, balance FROM accounts WHERE user_id=%s ORDER BY account_name",
            (user["user_id"],)
        )
        rows = cursor.fetchall()
        accounts = [{"name": r[0], "balance": float(r[1])} for r in rows]
        return {"accounts": accounts}
    finally:
        cursor.close()
        conn.close()

# ── POST setup — only allowed ONCE per user ───────────────────
class AccountItem(BaseModel):
    id: str
    name: str
    nickname: Optional[str] = ""
    icon: str
    color: str
    balance: float = 0

class FinanceSetup(BaseModel):
    currency: str
    currSym: Optional[str] = "৳"
    income: Optional[float] = 0
    savings: Optional[float] = 0
    incoming: Optional[float] = 0
    liabilities: Optional[float] = 0
    debt: Optional[float] = 0
    note: Optional[str] = ""
    accounts: Optional[List[AccountItem]] = []

@app.post("/setup")
def setup_finances(data: FinanceSetup, token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user:
        raise HTTPException(status_code=401, detail="Not logged in")

    user_id = user["user_id"]

    if has_finance_setup(user_id):
        raise HTTPException(
            status_code=409,
            detail="Finance setup already exists. Use /update_finances to edit."
        )

    conn, cursor = get_db()
    try:
        cursor.execute(
            "INSERT INTO finance_setup (user_id, currency, income, liabilities, debt, note) VALUES (%s,%s,%s,%s,%s,%s)",
            (user_id, data.currency, data.income, data.liabilities, data.debt, data.note)
        )
        existing_names = {(acc.nickname or acc.name).strip().lower() for acc in data.accounts}
        if "cash" not in existing_names:
            cursor.execute(
                "INSERT INTO accounts (user_id, account_name, balance) VALUES (%s, 'Cash', %s)",
                (user_id, data.income)
            )

        for acc in data.accounts:
            cursor.execute(
                "INSERT INTO accounts (user_id, account_name, balance) VALUES (%s,%s,%s)",
                (user_id, acc.nickname or acc.name, acc.balance)
            )

        conn.commit()
        return {"status": "ok"}
    finally:
        cursor.close()
        conn.close()

# ── PATCH — edit existing finance setup ───────────────────────
class FinanceUpdate(BaseModel):
    income: Optional[float] = None
    liabilities: Optional[float] = None
    debt: Optional[float] = None
    note: Optional[str] = None

@app.patch("/update_finances")
def update_finances(data: FinanceUpdate, token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user:
        raise HTTPException(status_code=401)

    user_id = user["user_id"]
    conn, cursor = get_db()
    try:
        old_income = None
        if data.income is not None:
            cursor.execute(
                "SELECT income FROM finance_setup WHERE user_id=%s ORDER BY id DESC LIMIT 1",
                (user_id,)
            )
            row = cursor.fetchone()
            old_income = float(row[0]) if row else 0

        fields, values = [], []
        if data.income      is not None: fields.append("income=%s");      values.append(data.income)
        if data.liabilities is not None: fields.append("liabilities=%s"); values.append(data.liabilities)
        if data.debt        is not None: fields.append("debt=%s");        values.append(data.debt)
        if data.note        is not None: fields.append("note=%s");        values.append(data.note)

        if fields:
            values.append(user_id)
            cursor.execute(
                f"UPDATE finance_setup SET {', '.join(fields)} WHERE user_id=%s ORDER BY id DESC LIMIT 1",
                values
            )

            # Keep the Cash account in step with income changes, without
            # wiping out money that's already been spent from it.
            if data.income is not None and old_income is not None:
                income_delta = data.income - old_income
                cursor.execute(
                    "UPDATE accounts SET balance = balance + %s WHERE user_id=%s AND account_name='Cash'",
                    (income_delta, user_id)
                )

            conn.commit()

        return {"status": "ok"}
    finally:
        cursor.close()
        conn.close()
# ── Add account (edit mode) ────────────────────────────────────
class NewAccount(BaseModel):
    account_name: str
    balance: float = 0

@app.post("/add_account")
def add_account(data: NewAccount, token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user:
        raise HTTPException(status_code=401)

    conn, cursor = get_db()
    try:
        cursor.execute(
            "SELECT id FROM accounts WHERE user_id=%s AND account_name=%s",
            (user["user_id"], data.account_name)
        )
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail="Account with this name already exists")

        cursor.execute(
            "INSERT INTO accounts (user_id, account_name, balance) VALUES (%s,%s,%s)",
            (user["user_id"], data.account_name, data.balance)
        )
        conn.commit()
        return {"status": "ok", "id": cursor.lastrowid}
    finally:
        cursor.close()
        conn.close()

# ── Update account balance (edit mode) ────────────────────────
class AccountUpdate(BaseModel):
    balance: float

@app.patch("/update_account/{account_id}")
def update_account(account_id: int, data: AccountUpdate, token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user:
        raise HTTPException(status_code=401)

    conn, cursor = get_db()
    try:
        cursor.execute(
            "UPDATE accounts SET balance=%s WHERE id=%s AND user_id=%s",
            (data.balance, account_id, user["user_id"])
        )
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Account not found")
        return {"status": "ok"}
    finally:
        cursor.close()
        conn.close()

# ── Delete account ─────────────────────────────────────────────
@app.delete("/delete_account/{account_id}")
def delete_account(account_id: int, token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user:
        raise HTTPException(status_code=401)

    conn, cursor = get_db()
    try:
        cursor.execute(
            "DELETE FROM accounts WHERE id=%s AND user_id=%s",
            (account_id, user["user_id"])
        )
        conn.commit()
        return {"status": "ok"}
    finally:
        cursor.close()
        conn.close()

# ── Add expenses — deduct from account balance ─────────────────
class ExpenseItem(BaseModel):
    category: str
    amount: float
    payment_method: Optional[str] = ""
    expense_date: str
    note: Optional[str] = ""

class ExpenseBatch(BaseModel):
    expenses: List[ExpenseItem]

from datetime import date

def apply_due_expenses(cursor, conn, user_id):
    """Applies any past-due 'planned' expenses to balance/income, then marks them applied."""
    cursor.execute(
        "SELECT id, amount, payment_method FROM expense WHERE user_id=%s AND applied=0 AND expense_date<=CURDATE()",
        (user_id,)
    )
    due = cursor.fetchall()
    for exp_id, amount, payment_method in due:
        if payment_method:
            cursor.execute(
                "SELECT id, balance FROM accounts WHERE user_id=%s AND account_name=%s",
                (user_id, payment_method)
            )
            acc = cursor.fetchone()
            if acc:
                new_balance = float(acc[1]) - float(amount)
                cursor.execute("UPDATE accounts SET balance=%s WHERE id=%s", (new_balance, acc[0]))
            cursor.execute(
                "UPDATE finance_setup SET income=GREATEST(0, income-%s) WHERE user_id=%s ORDER BY id DESC LIMIT 1",
                (amount, user_id)
            )
        cursor.execute("UPDATE expense SET applied=1 WHERE id=%s", (exp_id,))
    if due:
        conn.commit()
@app.post("/add_expenses")
def add_expenses(data: ExpenseBatch, token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user:
        raise HTTPException(status_code=401)
    if not data.expenses:
        raise HTTPException(status_code=400, detail="No expenses provided")

    user_id = user["user_id"]
    today_str = date.today().isoformat()
    conn, cursor = get_db()
    try:
        apply_due_expenses(cursor, conn, user_id)  # catch up anything now due

        warnings = []

        for exp in data.expenses:
            is_future = exp.expense_date > today_str
            applied_flag = 0 if is_future else 1

            cursor.execute("""
                INSERT INTO expense (user_id, catagory, amount, payment_method, expense_date, note, applied)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (user_id, exp.category, exp.amount,
                  exp.payment_method, exp.expense_date, exp.note, applied_flag))

            if is_future:
                warnings.append(
                    f"'{exp.category}' is scheduled for {exp.expense_date} — it'll be deducted from your balance once that date arrives."
                )
                continue

            if exp.payment_method:
                cursor.execute(
                    "SELECT id, balance FROM accounts WHERE user_id=%s AND account_name=%s",
                    (user_id, exp.payment_method)
                )
                acc = cursor.fetchone()
                if acc:
                    new_balance = float(acc[1]) - exp.amount
                    if new_balance < 0:
                        warnings.append(
                            f"Low balance warning: {exp.payment_method} went below ৳0 after this expense."
                        )
                    cursor.execute("UPDATE accounts SET balance=%s WHERE id=%s", (new_balance, acc[0]))
                cursor.execute("""
                    UPDATE finance_setup SET income = GREATEST(0, income - %s)
                    WHERE user_id=%s ORDER BY id DESC LIMIT 1
                """, (exp.amount, user_id))

        conn.commit()
        return {"status": "ok", "count": len(data.expenses), "warnings": warnings}
    finally:
        cursor.close()
        conn.close()

# ── Account status for dashboard ──────────────────────────────
@app.get("/account_status")
def account_status(token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user:
        raise HTTPException(status_code=401)

    user_id = user["user_id"]
    conn, cursor = get_db()
    try:
        apply_due_expenses(cursor, conn, user_id) 
        cursor.execute(
            "SELECT account_name, balance FROM accounts WHERE user_id=%s",
            (user_id,)
        )
        accounts = [{"name": r[0], "balance": float(r[1])} for r in cursor.fetchall()]

        cursor.execute("""
            SELECT COALESCE(SUM(amount),0) FROM expense
            WHERE user_id=%s AND expense_date=CURDATE()
        """, (user_id,))
        today_total = float(cursor.fetchone()[0])

        cursor.execute("""
            SELECT COALESCE(SUM(amount),0) FROM expense
            WHERE user_id=%s
              AND MONTH(expense_date)=MONTH(CURDATE())
              AND YEAR(expense_date)=YEAR(CURDATE())
        """, (user_id,))
        month_total = float(cursor.fetchone()[0])

        cursor.execute(
            "SELECT income FROM finance_setup WHERE user_id=%s ORDER BY id DESC LIMIT 1",
            (user_id,)
        )
        row = cursor.fetchone()
        income = float(row[0]) if row else 0

        return {
            "accounts":    accounts,
            "today_total": today_total,
            "month_total": month_total,
            "income":      income
        }
    finally:
        cursor.close()
        conn.close()

# ── All other protected pages ──────────────────────────────────
@app.get("/dashboard")
def dashboard(token: str = Cookie(default=None)):
    return protected(token, "dashboard.html")

@app.get("/getstarted")
def getstarted(token: str = Cookie(default=None)):
    return protected(token, "getstarted.html")

@app.get("/add_expense")
def add_expense(token: str = Cookie(default=None)):
    return protected(token, "add_expense.html")

@app.get("/expense_summary")
def expense_summary(token: str = Cookie(default=None)):
    return protected(token, "expense_summary.html")

@app.get("/analytics")
def analytics(token: str = Cookie(default=None)):
    return protected(token, "analytics.html")

@app.get("/goals")
def goals(token: str = Cookie(default=None)):
    return protected(token, "goals.html")

@app.get("/income")
def income(token: str = Cookie(default=None)):
    return protected(token, "income.html")

@app.get("/budget")
def budget(token: str = Cookie(default=None)):
    return protected(token, "budget.html")

@app.get("/health")
def health_page(token: str = Cookie(default=None)):
    return protected(token, "health.html")

@app.get("/monthly_spent")
def monthly_spent(token: str = Cookie(default=None)):
    return protected(token, "monthly_chart.html")

@app.get("/waste")
def waste_page(token: str = Cookie(default=None)):
    return protected(token, "waste.html")

# ── Goals ─────────────────────────────────────────────────────
class GoalItem(BaseModel):
    name: str
    target: float
    saved: Optional[float] = 0
    deadline: Optional[str] = None
    note: Optional[str] = ""

@app.get("/goals_list")
def goals_list(token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user: raise HTTPException(status_code=401)
    conn, cursor = get_db()
    try:
        cursor.execute(
            "SELECT id, name, target, saved, deadline, note FROM goals WHERE user_id=%s ORDER BY created_at DESC",
            (user["user_id"],)
        )
        rows = cursor.fetchall()
        return {"goals": [
            {"id":r[0],"name":r[1],"target":float(r[2]),"saved":float(r[3]),
             "deadline":str(r[4]) if r[4] else None,"note":r[5]}
            for r in rows
        ]}
    finally:
        cursor.close()
        conn.close()

@app.post("/goals")
def create_goal(data: GoalItem, token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user: raise HTTPException(status_code=401)
    conn, cursor = get_db()
    try:
        cursor.execute(
            "INSERT INTO goals (user_id,name,target,saved,deadline,note) VALUES (%s,%s,%s,%s,%s,%s)",
            (user["user_id"],data.name,data.target,data.saved,data.deadline,data.note)
        )
        conn.commit()
        return {"status":"ok","id":cursor.lastrowid}
    finally:
        cursor.close()
        conn.close()

@app.put("/goals/{goal_id}")
def update_goal(goal_id: int, data: GoalItem, token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user: raise HTTPException(status_code=401)
    conn, cursor = get_db()
    try:
        cursor.execute(
            "UPDATE goals SET name=%s,target=%s,saved=%s,deadline=%s,note=%s WHERE id=%s AND user_id=%s",
            (data.name,data.target,data.saved,data.deadline,data.note,goal_id,user["user_id"])
        )
        conn.commit()
        return {"status":"ok"}
    finally:
        cursor.close()
        conn.close()

class SaveAmount(BaseModel):
    amount: float

@app.post("/goals/{goal_id}/save")
def add_to_goal(goal_id: int, data: SaveAmount, token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user: raise HTTPException(status_code=401)
    conn, cursor = get_db()
    try:
        cursor.execute(
            "UPDATE goals SET saved = saved + %s WHERE id=%s AND user_id=%s",
            (data.amount, goal_id, user["user_id"])
        )
        conn.commit()
        return {"status":"ok"}
    finally:
        cursor.close()
        conn.close()

@app.delete("/goals/{goal_id}")
def delete_goal(goal_id: int, token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user: raise HTTPException(status_code=401)
    conn, cursor = get_db()
    try:
        cursor.execute("DELETE FROM goals WHERE id=%s AND user_id=%s", (goal_id, user["user_id"]))
        conn.commit()
        return {"status":"ok"}
    finally:
        cursor.close()
        conn.close()

# ── Budget ────────────────────────────────────────────────────
class BudgetItem(BaseModel):
    category: str
    custom_name: Optional[str] = ""
    amount: float
    period: str
    start_date: str
    end_date: Optional[str] = None
    is_bad_habit: int = 0

@app.post("/budget")
def save_budget(data: BudgetItem, token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user: raise HTTPException(status_code=401)
    user_id = user["user_id"]
    conn, cursor = get_db()
    try:
        cursor.execute(
            "SELECT id FROM budget WHERE user_id=%s AND category=%s",
            (user_id, data.category)
        )
        existing = cursor.fetchone()

        if existing:
            cursor.execute("""
                UPDATE budget SET amount=%s, period=%s, start_date=%s, end_date=%s,
                    is_bad_habit=%s, custom_name=%s WHERE id=%s
            """, (data.amount, data.period, data.start_date,
                  data.end_date, data.is_bad_habit, data.custom_name, existing[0]))
            conn.commit()
            return {"status": "updated", "id": existing[0]}

        cursor.execute("""
            INSERT INTO budget (user_id,category,custom_name,amount,period,start_date,end_date,is_bad_habit)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """, (user_id, data.category, data.custom_name,
              data.amount, data.period, data.start_date,
              data.end_date, data.is_bad_habit))
        conn.commit()
        return {"status": "created", "id": cursor.lastrowid}

    except mysql.connector.IntegrityError:
        conn.rollback()
        cursor.execute(
            "SELECT id FROM budget WHERE user_id=%s AND category=%s",
            (user_id, data.category)
        )
        row = cursor.fetchone()
        if row:
            cursor.execute("""
                UPDATE budget SET amount=%s, period=%s, start_date=%s, end_date=%s,
                    is_bad_habit=%s, custom_name=%s WHERE id=%s
            """, (data.amount, data.period, data.start_date,
                  data.end_date, data.is_bad_habit, data.custom_name, row[0]))
            conn.commit()
            return {"status": "updated", "id": row[0]}
        raise HTTPException(status_code=500, detail="Could not save budget")
    finally:
        cursor.close()
        conn.close()

@app.get("/budgets")
def get_budgets(token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user: raise HTTPException(status_code=401)
    conn, cursor = get_db()
    try:
        cursor.execute("""
            SELECT id, category, custom_name, amount, period, start_date, end_date, is_bad_habit
            FROM budget WHERE user_id=%s ORDER BY created_at DESC
        """, (user["user_id"],))
        rows = cursor.fetchall()
        return {"budgets": [
            {"id": r[0], "category": r[1], "custom_name": r[2], "amount": float(r[3]),
             "period": r[4], "start_date": str(r[5]), "end_date": str(r[6]) if r[6] else None,
             "is_bad_habit": r[7]}
            for r in rows
        ]}
    finally:
        cursor.close()
        conn.close()

@app.delete("/budget/{budget_id}")
def delete_budget(budget_id: int, token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user: raise HTTPException(status_code=401)
    conn, cursor = get_db()
    try:
        cursor.execute("DELETE FROM budget WHERE id=%s AND user_id=%s", (budget_id, user["user_id"]))
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Budget not found")
        return {"status": "deleted"}
    finally:
        cursor.close()
        conn.close()

# ── Health score ───────────────────────────────────────────────
@app.get("/health_score")
def get_health_score(token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user: raise HTTPException(status_code=401)
    user_id = user["user_id"]
    conn, cursor = get_db()
    try:
        score = 100
        breakdown = {}

        # ── Budget adherence ────────────────────────────────
        cursor.execute("""
            SELECT
                b.category,
                b.amount,
                COALESCE((
                    SELECT SUM(e.amount)
                    FROM expense e
                    LEFT JOIN category_map cm ON cm.expense_category = e.catagory
                    WHERE e.user_id = b.user_id
                      AND MONTH(e.expense_date) = MONTH(CURDATE())
                      AND YEAR(e.expense_date) = YEAR(CURDATE())
                      AND COALESCE(cm.budget_category, e.catagory) = b.category
                ), 0) AS spent
            FROM budget b
            WHERE b.user_id=%s AND b.period='monthly'
        """, (user_id,))
        budgets = cursor.fetchall()

        over_count = 0
        if budgets:
            within = sum(1 for b in budgets if b[2] <= b[1])
            adherence = round((within / len(budgets)) * 40)
            score = score - (40 - adherence)
            breakdown["budget_adherence"] = adherence
            over_count = sum(1 for b in budgets if b[2] > b[1])
        else:
            breakdown["budget_adherence"] = 40  # nothing to measure against yet

        # ── Under-income bonus ───────────────────────────────
        cursor.execute("""
            SELECT COALESCE(SUM(amount),0) FROM expense
            WHERE user_id=%s
              AND MONTH(expense_date)=MONTH(CURDATE())
              AND YEAR(expense_date)=YEAR(CURDATE())
        """, (user_id,))
        total_spent = float(cursor.fetchone()[0])
        cursor.execute(
            "SELECT income FROM finance_setup WHERE user_id=%s ORDER BY id DESC LIMIT 1",
            (user_id,)
        )
        row = cursor.fetchone()
        income = float(row[0]) if row else 0
        if income > 0 and total_spent < income:
            score += 20
            breakdown["under_income"] = 20
        else:
            breakdown["under_income"] = 0

        # Cap the "positive side" of the score at 100 BEFORE penalties,
        # so the income bonus can restore a perfect score but can no
        # longer mask penalties applied after this point.
        score = min(100, score)

        # ── Over-budget penalty (applied AFTER the cap) ──────
        over_penalty = over_count * 3
        score -= over_penalty
        breakdown["over_budget_penalty"] = -over_penalty
        breakdown["over_budget_categories"] = over_count

        # ── Bad habits (applied AFTER the cap) ───────────────
        cursor.execute("""
            SELECT COUNT(DISTINCT e.catagory)
            FROM expense e
            WHERE e.user_id=%s
              AND MONTH(e.expense_date)=MONTH(CURDATE())
              AND YEAR(e.expense_date)=YEAR(CURDATE())
              AND e.catagory IN (
                  'smoking','vaping','drinking','betting','other_bad_habit'
              )
        """, (user_id,))
        bad = cursor.fetchone()[0]
        bad_penalty = min(bad * 5, 20)
        score -= bad_penalty
        breakdown["bad_habits_penalty"] = -bad_penalty

        score = max(0, min(100, score))
        breakdown["final_score"] = score

        cursor.execute("""
            INSERT INTO health_score (user_id, score, calculated_at, breakdown)
            VALUES (%s,%s,CURDATE(),%s)
            ON DUPLICATE KEY UPDATE score=%s, breakdown=%s
        """, (user_id, score, json.dumps(breakdown), score, json.dumps(breakdown)))
        conn.commit()

        return {"score": score, "breakdown": breakdown}
    finally:
        cursor.close()
        conn.close()

# ── Waste detector ────────────────────────────────────────────
# ── Waste detector ────────────────────────────────────────────
@app.get("/waste_detector")
def waste_detector(token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user: raise HTTPException(status_code=401)
    user_id = user["user_id"]
    conn, cursor = get_db()
    try:
        cursor.execute("""
            SELECT
                b.category,
                b.amount AS budget,
                COALESCE((
                    SELECT SUM(e.amount)
                    FROM expense e
                    LEFT JOIN category_map cm ON cm.expense_category = e.catagory
                    WHERE e.user_id = b.user_id
                      AND MONTH(e.expense_date) = MONTH(CURDATE())
                      AND YEAR(e.expense_date) = YEAR(CURDATE())
                      AND COALESCE(cm.budget_category, e.catagory) = b.category
                ), 0) AS spent
            FROM budget b
            WHERE b.user_id=%s AND b.period='monthly'
            HAVING spent > budget
        """, (user_id,))
        over_budget = [
            {"category": r[0], "budget": float(r[1]),
             "spent": float(r[2]), "over_by": float(r[2]-r[1])}
            for r in cursor.fetchall()
        ]

        cursor.execute("""
            SELECT catagory, COUNT(*) as cnt, SUM(amount) as total
            FROM expense
            WHERE user_id=%s
              AND MONTH(expense_date)=MONTH(CURDATE())
              AND YEAR(expense_date)=YEAR(CURDATE())
            GROUP BY catagory HAVING cnt > 10 ORDER BY total DESC
        """, (user_id,))
        repeated = [
            {"category": r[0], "count": r[1], "total": float(r[2])}
            for r in cursor.fetchall()
        ]

        cursor.execute("""
            SELECT e.catagory, SUM(e.amount) as total
            FROM expense e
            LEFT JOIN category_map cm ON cm.expense_category = e.catagory
            LEFT JOIN budget b ON b.category = COALESCE(cm.budget_category, e.catagory)
              AND b.is_bad_habit = 1 AND b.user_id = %s
            WHERE e.user_id=%s
              AND MONTH(e.expense_date)=MONTH(CURDATE())
              AND YEAR(e.expense_date)=YEAR(CURDATE())
              AND (
                    b.id IS NOT NULL
                    OR e.catagory IN ('smoking','vaping','drinking','betting','other_bad_habit')
                  )
            GROUP BY e.catagory
        """, (user_id, user_id))
        bad_habits = [
            {"category": r[0], "total": float(r[1])}
            for r in cursor.fetchall()
        ]

        return {
            "over_budget":    over_budget,
            "repeated_small": repeated,
            "bad_habits":     bad_habits
        }
    finally:
        cursor.close()
        conn.close()
        from typing import Optional

@app.get("/monthly_chart")
def monthly_chart(month: Optional[int] = None, year: Optional[int] = None, token: str = Cookie(default=None)):
    user = auth_check(token)
    if not user: raise HTTPException(status_code=401)
    conn, cursor = get_db()
    try:
        target_month = month or date.today().month
        target_year = year or date.today().year
        print(f"[monthly_chart] user_id={user['user_id']} month={target_month} year={target_year}")  # TEMP debug line

        cursor.execute("""
            SELECT COALESCE(cm.budget_category, e.catagory, 'Uncategorised') as cat,
                   SUM(e.amount) as total
            FROM expense e
            LEFT JOIN category_map cm ON cm.expense_category=e.catagory
            WHERE e.user_id=%s
              AND MONTH(e.expense_date)=%s
              AND YEAR(e.expense_date)=%s
            GROUP BY cat ORDER BY total DESC
        """, (user["user_id"], target_month, target_year))
        rows = cursor.fetchall()
        print(f"[monthly_chart] rows returned: {rows}")  # TEMP debug line
        return {"data": [{"category": r[0], "total": float(r[1])} for r in rows]}
    finally:
        cursor.close()
        conn.close()