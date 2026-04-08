from odoo import models, fields, api
from odoo.exceptions import UserError


class RepairAssistance(models.Model):
    _name = 'repair.assistance'
    _description = 'Roadside Assistance Coordination'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(default="New", readonly=True, copy=False)

    # 🔗 LINK TO REQUEST
    repair_request_id = fields.Many2one(
        'repair.request',
        string="Repair Request",
        required=True
    )

    vehicle_id = fields.Many2one(
        'fleet.vehicle',
        related='repair_request_id.vehicle_id',
        store=True
    )

    driver_id = fields.Many2one(
        'res.partner',
        related='repair_request_id.driver_id',
        store=True
    )

    location = fields.Char(
        related='repair_request_id.location',
        store=True
    )

    # ========================
    # ASSISTANCE TYPES
    # ========================
    assistance_type = fields.Selection([
        ('mobile', 'Mobile Repair Unit'),
        ('towing', 'Towing Service'),
    ], required=True)

    service_provider = fields.Char(string="Service Provider")

    eta = fields.Datetime(string="Estimated Arrival Time")

    notes = fields.Text(string="Notes")

    # ========================
    # STATUS
    # ========================
    state = fields.Selection([
        ('draft', 'Draft'),
        ('dispatched', 'Dispatched'),
        ('in_progress', 'In Progress'),
        ('done', 'Completed'),
    ], default='draft', tracking=True)

    # ========================
    # SEQUENCE
    # ========================
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('repair.assistance') or 'New'
        return super().create(vals_list)

    # ========================
    # ACTIONS
    # ========================
    def action_dispatch(self):
        for rec in self:
            if not rec.assistance_type:
                raise UserError("Select assistance type first!")
            rec.state = 'dispatched'

    def action_start(self):
        for rec in self:
            rec.state = 'in_progress'

    def action_complete(self):
        for rec in self:
            rec.state = 'done'