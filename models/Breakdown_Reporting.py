from odoo import models, fields, api
from odoo.exceptions import UserError


class RepairBreakdown(models.Model):
    _name = 'repair.breakdown'
    _description = 'Breakdown Report'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ========================
    # BASIC INFO
    # ========================
    name = fields.Char(
        string="Breakdown Reference",
        default="New",
        readonly=True,
        copy=False
    )

    vehicle_id = fields.Many2one(
        'fleet.vehicle',
        string="Vehicle",
        required=True,
        tracking=True
    )

    driver_id = fields.Many2one(
        'res.partner',
        string="Driver",
        required=True
    )

    location = fields.Char(
        string="Breakdown Location",
        required=True
    )

    description = fields.Text(
        string="Issue Description",
        required=True
    )

    # ========================
    # BRS REQUIRED FIELDS
    # ========================
    severity = fields.Selection([
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('critical', 'Critical')
    ], string="Severity", required=True, tracking=True)

    is_emergency = fields.Boolean(
        string="Emergency Case"
    )

    date_reported = fields.Datetime(
        string="Reported Time",
        default=fields.Datetime.now
    )

    photo = fields.Binary(
        string="Breakdown Photo"
    )

    photo_filename = fields.Char(
        string="Photo Filename"
    )

    # ========================
    # STATE MANAGEMENT
    # ========================
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('done', 'Processed')
    ], default='draft', tracking=True)

    # ========================
    # LINK TO REPAIR REQUEST
    # ========================
    repair_request_id = fields.Many2one(
        'repair.request',
        string="Repair Request",
        readonly=True
    )

    # ========================
    # AUTO SEQUENCE
    # ========================
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('repair.breakdown') or 'New'
        return super().create(vals_list)

    # ========================
    # ACTIONS
    # ========================

    def action_submit(self):
        """Move breakdown to submitted state"""
        for rec in self:
            rec.state = 'submitted'

    def action_create_request(self):
        """Create Repair Request from Breakdown"""
        for rec in self:

            # Prevent duplicate
            if rec.repair_request_id:
                raise UserError("Repair Request already created for this breakdown!")

            # Validation
            if not rec.vehicle_id or not rec.driver_id:
                raise UserError("Vehicle and Driver are required!")

            # 🔥 CREATE REPAIR REQUEST (FIXED)
            request = self.env['repair.request'].create({
                'vehicle_id': rec.vehicle_id.id,
                'driver_id': rec.driver_id.id,
                'location': rec.location,
                'description': rec.description,
                'severity': rec.severity,
                'is_emergency': rec.is_emergency,

                # ✅ FIX: COPY IMAGE
                'photo': rec.photo,
                'photo_filename': rec.photo_filename,
            })

            # Link
            rec.repair_request_id = request.id

            # Update state
            rec.state = 'done'

    def action_view_request(self):
        """Open linked Repair Request"""
        self.ensure_one()

        if not self.repair_request_id:
            raise UserError("No Repair Request linked!")

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'repair.request',
            'view_mode': 'form',
            'res_id': self.repair_request_id.id,
        }

    # ========================
    # CONSTRAINTS
    # ========================
    @api.constrains('vehicle_id', 'driver_id', 'location', 'description')
    def _check_required_fields(self):
        for rec in self:
            if not rec.vehicle_id or not rec.driver_id or not rec.location or not rec.description:
                raise UserError("All mandatory fields must be filled!")

    # ========================
    # ONCHANGE UX
    # ========================
    @api.onchange('severity')
    def _onchange_severity(self):
        """Auto set emergency for critical severity"""
        for rec in self:
            if rec.severity == 'critical':
                rec.is_emergency = True