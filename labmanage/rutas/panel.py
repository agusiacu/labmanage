from flask import Blueprint, render_template

bp = Blueprint("panel", __name__)


@bp.get("/")
def inicio():
    return render_template("panel.html")
