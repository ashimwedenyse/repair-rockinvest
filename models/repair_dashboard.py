from odoo import models, fields, api


class RepairDashboard(models.Model):
    _name = "repair.dashboard"
    _description = "Repair Dashboard"

    name = fields.Char(default="Dashboard")

    total_requests = fields.Integer(compute="_compute_dashboard")
    total_approved = fields.Integer(compute="_compute_dashboard")
    total_pending = fields.Integer(compute="_compute_dashboard")
    total_rejected = fields.Integer(compute="_compute_dashboard")
    total_cost = fields.Float(compute="_compute_dashboard")

    @api.depends()
    def _compute_dashboard(self):
        repair_model = self.env['repair.request']

        all_recs = repair_model.search([])

        for rec in self:
            rec.total_requests = len(all_recs)
            rec.total_approved = len(all_recs.filtered(lambda r: r.state == 'approved'))
            rec.total_pending = len(all_recs.filtered(lambda r: r.state == 'submitted'))
            rec.total_rejected = len(all_recs.filtered(lambda r: r.state == 'rejected'))
            rec.total_cost = sum(all_recs.mapped('estimated_cost'))