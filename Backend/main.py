from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
import mysql.connector

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")

# MYSQL CONNECTION - only once
db = mysql.connector.connect(
    host="localhost",
    user="root",
    password="f@h6767MEME",
    database="trackyourtaka"
)
cursor = db.cursor()
@app.get("/")
def root():
    return FileResponse("static/home.html")


@app.get("/signup")
def get_signup():
    return FileResponse("static/signup.html")


@app.post("/signup", response_class=HTMLResponse)
def post_signup(
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    cp: str = Form(...)
):
    if password != cp:
        return "<h1>Passwords do not match ❌</h1>"

    sql = "INSERT INTO users (username, email, password) VALUES (%s, %s, %s)"
    values = (name, email, password)
    cursor.execute(sql, values)
    db.commit()

    return f"""
    <html>
    <body style="font-family:Arial;text-align:center;margin-top:100px;">
        <h1>Sign up Successful ✅</h1>
        <h2>Welcome, {name}</h2>
    </body>
    </html>
    """


@app.get("/login")
def get_login():
    return FileResponse("static/login.html")


@app.post("/login", response_class=HTMLResponse)
def login(
    email: str = Form(...),
    password: str = Form(...)
):
    sql = "SELECT * FROM users WHERE email=%s AND password=%s"
    values = (email, password)
    cursor.execute(sql, values)
    user = cursor.fetchone()

    if user:
        return f"""
        <html>
        <body style="font-family:Arial;text-align:center;margin-top:100px;">
            <h1>You logged in successfully ✅</h1>
            <h2>Welcome, {email}</h2>
        </body>
        </html>
        """
    else:
        return """
        <html>
        <body style="font-family:Arial;text-align:center;margin-top:100px;">
            <h1>You are not signed up</h1>
            <a href="/signup">
                <button style="padding:10px 20px;font-size:18px;margin-top:20px;cursor:pointer;">
                    Go To Signup
                </button>
            </a>
        </body>
        </html>
        """


@app.post("/setup", response_class=HTMLResponse)
def setup_finances(
    currency: str = Form(...),
    income: int = Form(...),
    savings: int = Form(...),
    liabilities: int = Form(...),
    debt: int = Form(...),
    incoming: int = Form(...),
    note: str = Form("")
):
    remaining_money = income + incoming + savings - liabilities - debt

    return f"""
    <html>
    <body>
        <h1>Finance Setup Complete</h1>
        <p><strong>Currency:</strong> {currency.upper()}</p>
        <p><strong>Monthly Income:</strong> ৳{income}</p>
        <p><strong>Current Savings:</strong> ৳{savings}</p>
        <p><strong>Liabilities:</strong> ৳{liabilities}</p>
        <p><strong>Debt Payments:</strong> ৳{debt}</p>
        <p><strong>Expected Incoming Money:</strong> ৳{incoming}</p>
        <p><strong>Note:</strong> {note}</p>
        <hr>
        <h2>Estimated Remaining Money: ৳{remaining_money}</h2>
    </body>
    </html>
    """
@app.get("/getstarted")
def getstarted():
    return FileResponse("static/getstarted.html")

@app.get("/add-expense")
def add_expense():
    return FileResponse("static/add-expense.html")

@app.get("/analytics")
def analytics():
    return FileResponse("static/analytics.html")

@app.get("/goals")
def goals():
    return FileResponse("static/goals.html")

@app.get("/income")
def income():
    return FileResponse("static/income.html")