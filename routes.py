"""
Author: Donal Fahy
Contributing:
"""

from flask import Blueprint, request, render_template, jsonify
from views import generate_response, chat_memory, file_manager

bp = Blueprint("bp", __name__)


@bp.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        return generate_response()
    else:
        return render_template("index.html")


@bp.route("/clear_memory", methods=["POST"])
def clear_memory():
    chat_memory.clear()
    return jsonify({"message": "Chat memory cleared successfully"})


@bp.route("/view_log")
def view_log():
    try:
        chat_log = file_manager.read_log()
    except Exception as e:
        chat_log = f"No log file found."
    return chat_log


@bp.route("/delete_log", methods=["POST"])
def delete_log():
    file_manager.delete()
    return jsonify({"message": "Chat log deleted successfully"})


@bp.route("/archive_log", methods=["POST"])
def archive_log():
    file_manager.archive()
    return jsonify({"message": "Chat log archived successfully"})


@bp.route("/list_archives")
def list_archives():
    try:
        archives = file_manager.list_archives()
        return jsonify(archives)
    except Exception as e:
        return jsonify([])


@bp.route("/unarchive_log", methods=["POST"])
def unarchive_log():
    data = request.get_json()
    archive_filename = data.get("filename")
    result = file_manager.unarchive(archive_filename)
    return jsonify({"message": result})
