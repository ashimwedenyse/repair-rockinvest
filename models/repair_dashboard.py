from odoo import models, fields, api


class RepairDashboard(models.Model):
    _name = "repair.dashboard"
    _description = "Repair Dashboard"

    name = fields.Char(default="Dashboard")

    # =========================
    # REQUEST KPIs
    # =========================
    total_requests = fields.Integer(string="Total Requests", compute="_compute_dashboard")
    total_approved = fields.Integer(string="Approved Requests", compute="_compute_dashboard")
    total_pending = fields.Integer(string="Pending Requests", compute="_compute_dashboard")
    total_rejected = fields.Integer(string="Rejected Requests", compute="_compute_dashboard")
    completion_rate = fields.Float(compute="_compute_dashboard")
    approval_rate = fields.Float(compute="_compute_dashboard")

    # =========================
    # REPAIR ORDER KPIs
    # =========================
    total_repairs = fields.Integer(string="Total Repairs", compute="_compute_dashboard")
    completed_repairs = fields.Integer(string="Completed Repairs", compute="_compute_dashboard")
    delayed_repairs = fields.Integer(string="Delayed Repairs", compute="_compute_dashboard")

    # =========================
    # COST KPI
    # =========================
    total_cost = fields.Float(string="Total Repair Cost", compute="_compute_dashboard")

    @api.depends()
    def _compute_dashboard(self):
        request_model = self.env['repair.request']
        order_model = self.env['repair.order']

        all_requests = request_model.search([])
        all_orders = order_model.search([])

        for rec in self:
            rec.total_requests = len(all_requests)
            rec.total_approved = len(all_requests.filtered(lambda r: r.state == 'approved'))
            rec.total_pending = len(all_requests.filtered(lambda r: r.state == 'submitted'))
            rec.total_rejected = len(all_requests.filtered(lambda r: r.state == 'rejected'))

            rec.total_repairs = len(all_orders)
            rec.completed_repairs = len(all_orders.filtered(lambda r: r.state == 'done'))
            rec.delayed_repairs = len(all_orders.filtered(lambda r: r.sla_status == 'late'))

            rec.total_cost = sum(all_orders.mapped('total_cost'))

       
            rec.approval_rate = (rec.total_approved / rec.total_requests * 100) if rec.total_requests else 0
            rec.completion_rate = (rec.completed_repairs / rec.total_repairs * 100) if rec.total_repairs else 0