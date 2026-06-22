from flask import render_template, request, redirect, url_for, flash, Blueprint, abort

from services import (
    DateTimeService, CategoryService, ExpenseService,
    BudgetService, CsvService
)
from money import format_money

main_bp = Blueprint('main', __name__)


@main_bp.route('/')
def index():
    result = ExpenseService.get_latest()
    categories = CategoryService.get_all()
    now = DateTimeService.local_now().strftime('%Y-%m-%dT%H:%M')
    return render_template(
        'index.html',
        expenses=result['expenses'],
        categories=categories,
        total=result['total'],
        now=now,
    )


@main_bp.route('/add', methods=['POST'])
def add_expense():
    amount_raw = request.form.get('amount')
    category_id = request.form.get('category', type=int)
    note = request.form.get('note', '').strip()
    spent_at = request.form.get('spent_at')

    if not amount_raw or amount_raw.strip() == '':
        abort(400, description='金额不能为空')
    if category_id is None:
        abort(400, description='请选择有效的分类')

    try:
        expense = ExpenseService.add(amount_raw, category_id, note, spent_at)
        flash(
            f'已添加：¥{format_money(expense["amount"])} - {expense["category_name"]}',
            'success'
        )
    except ValueError as e:
        abort(400, description=str(e))

    return redirect(url_for('main.index'))


@main_bp.route('/delete/<int:expense_id>', methods=['POST'])
def delete_expense(expense_id):
    try:
        expense = ExpenseService.delete(expense_id)
        flash(
            f'已删除：¥{format_money(expense["amount"])} - {expense["category_name"]}',
            'success'
        )
    except ValueError:
        abort(404, description='记录不存在')

    return redirect(url_for('main.index'))


@main_bp.route('/summary')
def summary():
    all_months = ExpenseService.get_distinct_months()

    selected_month = request.args.get('month')
    if not selected_month and all_months:
        selected_month = all_months[0]
    if not selected_month:
        selected_month = DateTimeService.current_month()

    summary_result = ExpenseService.get_monthly_summary(selected_month)
    trend_data = ExpenseService.get_trend()

    trend_data_display = []
    for item in trend_data:
        trend_data_display.append({
            'month': item['month'],
            'total': float(item['total']),
        })

    summary_data_display = []
    for item in summary_result['summary_data']:
        summary_data_display.append({
            'category_id': item['category_id'],
            'category': item['category'],
            'icon': item['icon'],
            'color': item['color'],
            'total': float(item['total']),
            'budget': float(item['budget']),
            'remaining': float(item['remaining']),
            'over_budget': item['over_budget'],
        })

    return render_template(
        'summary.html',
        months=all_months,
        selected_month=selected_month,
        summary_data=summary_data_display,
        monthly_total=float(summary_result['monthly_total']),
        trend_data=trend_data_display,
    )


@main_bp.route('/budget', methods=['GET', 'POST'])
def budget():
    selected_month = request.args.get('month')
    if not selected_month:
        selected_month = DateTimeService.current_month()

    if request.method == 'POST':
        budgets = {}
        for cat in CategoryService.get_all():
            cat_id = cat['id']
            limit_str = request.form.get(f'budget_{cat_id}', '0')
            budgets[cat_id] = limit_str

        BudgetService.save_month(selected_month, budgets)
        flash('预算已保存！', 'success')
        return redirect(url_for('main.budget', month=selected_month))

    budget_data = BudgetService.get_by_month(selected_month)
    all_months = BudgetService.get_distinct_months()

    return render_template(
        'budget.html',
        months=all_months,
        selected_month=selected_month,
        budget_data=budget_data,
    )


@main_bp.route('/categories', methods=['GET'])
def categories_manage():
    categories = CategoryService.get_all_with_count()
    return render_template('categories.html', categories=categories)


@main_bp.route('/categories/add', methods=['POST'])
def category_add():
    name = request.form.get('name', '').strip()
    icon = request.form.get('icon', '📦').strip() or '📦'
    color = request.form.get('color', 'secondary').strip() or 'secondary'

    try:
        cat = CategoryService.add(name, icon, color)
        flash(f'已添加分类：{cat["name"]}', 'success')
    except ValueError as e:
        flash(str(e), 'danger')

    return redirect(url_for('main.categories_manage'))


@main_bp.route('/categories/delete/<int:cat_id>', methods=['POST'])
def category_delete(cat_id):
    new_cat_id = request.form.get('new_category_id', type=int)

    try:
        old_cat = CategoryService.delete(cat_id, new_cat_id)
        flash(f'已删除分类：{old_cat["name"]}', 'success')
    except ValueError as e:
        msg = str(e)
        if '需要选择迁移目标分类' in msg:
            old_category = CategoryService.get_by_id(cat_id)
            expense_count = None
            if old_category:
                from repository import CategoryRepository
                expense_count = CategoryRepository.count_expenses(cat_id)
            valid_cats = [
                c for c in CategoryService.get_all() if c['id'] != cat_id
            ]
            return render_template(
                'category_migrate.html',
                old_category=old_category,
                expense_count=expense_count,
                categories=valid_cats,
            )
        flash(msg, 'danger')

    return redirect(url_for('main.categories_manage'))


@main_bp.route('/import', methods=['GET', 'POST'])
def import_csv():
    if request.method == 'POST':
        file = request.files.get('csv_file')
        if not file or file.filename == '':
            flash('请选择要上传的 CSV 文件', 'danger')
            return redirect(url_for('main.import_csv'))

        if not file.filename.lower().endswith('.csv'):
            flash('请上传 CSV 格式的文件', 'danger')
            return redirect(url_for('main.import_csv'))

        content = file.read().decode('utf-8-sig')

        try:
            result = CsvService.import_from_file(content)
            success_count = result['success_count']
            skip_count = result['skip_count']
            skip_reasons = result['skip_reasons']

            flash(
                f'导入完成：成功 {success_count} 条，跳过 {skip_count} 条',
                'success' if success_count > 0 else 'warning',
            )

            if skip_reasons:
                reasons_text = '；'.join(skip_reasons[:10])
                if len(skip_reasons) > 10:
                    reasons_text += '...'
                flash('跳过原因：' + reasons_text, 'info')
        except ValueError as e:
            flash(str(e), 'danger')

        return redirect(url_for('main.import_csv'))

    return render_template('import.html')


def register_routes(app):
    app.register_blueprint(main_bp)
