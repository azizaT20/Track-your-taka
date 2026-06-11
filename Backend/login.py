# from fastapi import FastAPI, Form
# from fastapi.responses import HTMLResponse
# import mysql.connector
# from fastapi.staticfiles import StaticFiles


# app = FastAPI()
# app.mount("/static", StaticFiles(directory="static"), name="static")


# # MYSQL CONNECTION
# db = mysql.connector.connect(
#     host="localhost",
#     user="root",
#     password="f@h6767MEME",
#     database="trackyourtaka"
# )

# cursor = db.cursor()


# @app.post("/login", response_class=HTMLResponse)
# def login(
#     email: str = Form(...),
#     password: str = Form(...)
# ):

#     # INSERT INTO DATABASE
#     sql = "SELECT *FROM users WHERE  email=%s AND  password=%s" 

#     values = (email, password)

#     cursor.execute(sql, values)

#     user=cursor.fetchone()
#     if user:

#         return f"""
#         <html>

#         <body style="font-family:Arial;text-align:center;margin-top:100px;">

#             <h1>You logged in successfully ✅</h1>

#             <h2>Welcome, {email}</h2>

#         </body>

#         </html>
#         """
#     else:
#         return f"""
#         <html>

#         <body style="font-family:Arial;text-align:center;margin-top:100px;">

#             <h1>You are not signed up</h1>

#           <a href="/static/signup.html">
#              <button style="
#                     padding:10px 20px;
#                     font-size:18px;
#                     margin-top:20px;
#                     cursor:pointer;
#                 ">
#                     Go To Signup
#                 </button>

#             </a>

#         </body>

#         </html>
#         """