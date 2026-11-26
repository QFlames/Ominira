from fastapi import FastAPI

app = FastAPI()

@app.get("/")
def home():
    return {"message": "Blind-Safe Banking Layer is running"}
