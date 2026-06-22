from flask import Flask

from config import Config
from repository import CategoryRepository, ExpenseRepository, BudgetRepository
from routes import register_routes


def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = Config.SECRET_KEY
    init_database()
    register_routes(app)
    return app


def init_database():
    CategoryRepository.init_table()
    ExpenseRepository.init_table()
    BudgetRepository.init_table()


app = create_app()


if __name__ == '__main__':
    app.run(debug=Config.DEBUG, port=Config.PORT)
