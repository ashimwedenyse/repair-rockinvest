from odoo import models, fields, api


class RepairTimeLog(models.Model):
    _name = 'repair.time.log'
    _description = 'Repair Time Log'

    repair_id = fields.Many2one(
        'repair.order',
        string="Repair Order",
        required=True,
        ondelete='cascade'
    )

    technician_id = fields.Many2one(
        'res.users',
        string="Technician",
        required=True
    )

    start_time = fields.Datetime(string="Start Time", required=True)
    end_time = fields.Datetime(string="End Time")

    hours = fields.Float(
        string="Hours",
        compute="_compute_hours",
        store=True
    )

    @api.depends('start_time', 'end_time')
    def _compute_hours(self):
        for rec in self:
            if rec.start_time and rec.end_time:
                delta = rec.end_time - rec.start_time
                rec.hours = delta.total_seconds() / 3600
            else:
                rec.hours = 0