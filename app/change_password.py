from app.security import hash_password
from app.database import SessionLocal
from app.models import User

username = "demo-inspector"
new_password = input("Enter your new password: ")

db = SessionLocal()
try:
    user = db.query(User).filter(User.username == username).first()
    if not user:
        print("Inspector account not found.")
    else:
        user.password_hash = hash_password(new_password)
        db.commit()
        print("Password updated successfully!")
finally:
    db.close()