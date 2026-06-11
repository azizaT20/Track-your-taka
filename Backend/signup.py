# from fastapi import FastAPI, Form
# from fastapi.responses import FileResponse, HTMLResponse
# import mysql.connector

# app = FastAPI()


# # MYSQL CONNECTION
# db = mysql.connector.connect(
#     host="localhost",
#     user="root",
#     password="f@h6767MEME",
#     database="trackyourtaka"
# )

# cursor = db.cursor()


# @app.get("/signup")
# def get_signup():
#     return FileResponse("signup.html") 


# @app.post("/signup", response_class=HTMLResponse)  
# def post_signup(
#     name: str = Form(...),
#     email: str = Form(...),
#     password: str = Form(...),
#     cp: str = Form(...)
# ):
#   #checking password match 
#     if password != cp:
#         return "<h1>Passwords do not match❌</h1>"
  

#     sql = "INSERT INTO users ( username , email, password) VALUES (%s, %s,%s)"

#     values = (name,email, password)

#     cursor.execute(sql, values)

#     db.commit()

#     return f"""
#     <html>

#     <body style="font-family:Arial;text-align:center;margin-top:100px;">

#         <h1>Sign up  Successful</h1>

#         <h2>Welcome, {name}</h2>

#     </body>

#     </html>
#     """