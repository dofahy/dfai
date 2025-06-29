"""
Author: Donal Fahy
Contributing:
"""

from flask import Flask
from routes import bp
from config import production

app = Flask(__name__)
app.register_blueprint(bp)

if __name__ == "__main__":
    if production == "true":
        app.run(host="0.0.0.0", debug=False)
    else:
        app.run(host="127.0.0.1", debug=True)
