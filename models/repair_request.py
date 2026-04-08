from odoo import models, fields, api
from odoo.exceptions import UserError


class RepairRequest(models.Model):
    _name = 'repair.request'
    _description = 'Repair Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ========================
    # BASIC INFO
    # ========================
    name = fields.Char(
        string="Request Number",
        required=True,
        copy=False,
        readonly=True,
        default='New'
    )

    vehicle_id = fields.Many2one(
        'fleet.vehicle',
        string="Vehicle",
        required=True
    )

    driver_id = fields.Many2one(
        'res.partner',
        string="Driver"
    )

    location = fields.Char(string="Breakdown Location")
    description = fields.Text(string="Issue Description")

    # ========================
    # 🔥 BRS EXTENSION FIELDS
    # ========================
    severity = fields.Selection([
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('critical', 'Critical')
    ], string="Severity", default='low', tracking=True)

    reported_time = fields.Datetime(
        string="Reported Time",
        default=fields.Datetime.now
    )

    photo = fields.Binary(string="Breakdown Photo")
    photo_filename = fields.Char(string="Photo Filename")

    is_emergency = fields.Boolean(string="Emergency Case")

    # ========================
    # COST ESTIMATION
    # ========================
    estimated_labor_cost = fields.Float(string="Estimated Labor Cost")
    estimated_parts_cost = fields.Float(string="Estimated Parts Cost")

    total_estimated_cost = fields.Float(
        string="Total Estimated Cost",
        compute="_compute_total_cost",
        store=True
    )

    estimated_cost = fields.Float(string="Estimated Cost")

    # ========================
    # FUTURE (DIAGNOSIS)
    # ========================
    diagnosis_notes = fields.Text(string="Diagnosis Notes")

    technician_id = fields.Many2one(
        'res.users',
        string="Technician"
    )

    # ========================
    # EXISTING FIELDS
    # ========================
    priority = fields.Selection([
        ('low', 'Low'),
        ('normal', 'Normal'),
        ('high', 'High'),
        ('emergency', 'Emergency')
    ], default='normal', tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected')
    ], default='draft', tracking=True)

    date_reported = fields.Datetime(
        default=fields.Datetime.now
    )

    repair_order_id = fields.Many2one(
        'repair.order',
        string="Repair Order",
        readonly=True
    )
    assistance_ids = fields.One2many(
    'repair.assistance',
    'repair_request_id',
    string="Roadside Assistance"
    )

    # ========================
    # EMERGENCY AUTO LOGIC
    # ========================
    @api.onchange('severity')
    def _onchange_severity(self):
        for rec in self:
            if rec.severity == 'critical':
                rec.is_emergency = True
                rec.priority = 'emergency'

    # ========================
    # COMPUTE METHODS
    # ========================
    @api.depends('estimated_labor_cost', 'estimated_parts_cost')
    def _compute_total_cost(self):
        for rec in self:
            rec.total_estimated_cost = rec.estimated_labor_cost + rec.estimated_parts_cost
            rec.estimated_cost = rec.total_estimated_cost

    # ========================
    # AUTO SEQUENCE + BACKEND EMERGENCY
    # ========================
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:

            # 🔥 EMERGENCY AUTO (backend)
            if vals.get('severity') == 'critical':
                vals['is_emergency'] = True
                vals['priority'] = 'emergency'

            # 🔢 SEQUENCE
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('repair.request') or 'New'

        return super(RepairRequest, self).create(vals_list)

    # ========================
    # ACTIONS
    # ========================
    def action_submit(self):
        for rec in self:
            rec.state = 'submitted'

    def action_approve(self):
        for rec in self:

            if rec.repair_order_id:
                raise UserError("Repair Order already created!")

            # 🔥 VALIDATION
            if rec.estimated_labor_cost == 0 and rec.estimated_parts_cost == 0:
                raise UserError("Please fill cost estimation before approval")

            if not rec.description:
                raise UserError("Issue description is required")

            product = self.env['product.product'].search([], limit=1)
            if not product:
                raise UserError("Please create at least one product for repair orders.")

            repair_order = self.env['repair.order'].create({
                'name': rec.name,
                'product_id': product.id,
                'partner_id': rec.driver_id.id,

                # 🔗 LINK
                'repair_request_id': rec.id,

                # 🔥 BREAKDOWN DATA
                'vehicle_id': rec.vehicle_id.id,
                'location': rec.location,
                'description': rec.description,
                'photo': rec.photo,
                'photo_filename': rec.photo_filename,

                # 🔥 DIAGNOSIS
                'diagnosis_notes': rec.diagnosis_notes,

                # 🔥 COST
                'labor_cost': rec.estimated_labor_cost,
                'parts_cost': rec.estimated_parts_cost,
            })

            rec.repair_order_id = repair_order.id
            rec.state = 'approved'

    def action_reject(self):
        for rec in self:
            rec.state = 'rejected'

    # ========================
    # VIEW REPAIR ORDER
    # ========================
    def action_view_repair_order(self):
        self.ensure_one()

        if not self.repair_order_id:
            raise UserError("No Repair Order found.")

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'repair.order',
            'view_mode': 'form',
            'res_id': self.repair_order_id.id,
        }