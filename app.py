# Flask 앱, 라우트와 API
from flask import Flask, render_template

app = Flask(__name__)

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/posts/<post_id>")
def detail(post_id):
    return render_template("detail.html", post_id=post_id)

@app.route("/write")
def write():
    return render_template("write.html")

@app.route("/assistant")
def assistant():
    return render_template("assistant.html")

if __name__ == "__main__":
    app.run(debug=True)