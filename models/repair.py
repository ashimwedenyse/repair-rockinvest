from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError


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
            if not vals.get('name') or vals.get('name') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('repair.breakdown') or 'New'
        return super().create(vals_list)

    # ========================
    # ACTIONS
    # ========================
    def action_submit(self):
        for rec in self:
            rec.state = 'submitted'

    def action_create_request(self):
        for rec in self:

            if rec.repair_request_id:
                raise UserError("Repair Request already created for this breakdown!")

            if not rec.vehicle_id or not rec.driver_id:
                raise UserError("Vehicle and Driver are required!")

            request = self.env['repair.request'].create({
                'vehicle_id': rec.vehicle_id.id,
                'driver_id': rec.driver_id.id,
                'location': rec.location,
                'description': rec.description,
                'severity': rec.severity,
                'is_emergency': rec.is_emergency,
                'photo': rec.photo,
                'photo_filename': rec.photo_filename,
            })

            rec.repair_request_id = request.id
            rec.state = 'done'

    def action_view_request(self):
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
    # ONCHANGE
    # ========================
    @api.onchange('severity')
    def _onchange_severity(self):
        for rec in self:
            if rec.severity == 'critical':
                rec.is_emergency = True


# =====================================================
# ASSISTANCE (FIXED)
# =====================================================
class RepairAssistance(models.Model):
    _name = 'repair.assistance'
    _description = 'Roadside Assistance Coordination'

    name = fields.Char(default="New", readonly=True, copy=False)

    repair_request_id = fields.Many2one(
        'repair.request',
        string="Repair Request"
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

    assistance_type = fields.Selection([
        ('mobile', 'Mobile Repair Unit'),
        ('towing', 'Towing Service'),
    ], required=True)

    service_provider = fields.Char(string="Service Provider")
    eta = fields.Datetime(string="Estimated Arrival Time")
    notes = fields.Text(string="Notes")

    result = fields.Selection([
        ('fixed', 'Fixed On Site'),
        ('towed', 'Sent to Workshop')
    ], string="Result")

    repair_order_id = fields.Many2one(
        'repair.order',
        string="Repair Order",
        readonly=True
    )

    repair_order_count = fields.Integer(
        compute="_compute_repair_order_count"
    )

    def _compute_repair_order_count(self):
        for rec in self:
            rec.repair_order_count = 1 if rec.repair_order_id else 0

    state = fields.Selection([
        ('draft', 'Draft'),
        ('dispatched', 'Dispatched'),
        ('in_progress', 'In Progress'),
        ('approved', 'Completed'),
    ], default='draft')

    @api.constrains('assistance_type', 'repair_request_id')
    def _check_required_fields(self):
        for rec in self:
            if not rec.assistance_type:
                raise ValidationError("Assistance type is required!")
            if not rec.repair_request_id:
                raise ValidationError("Repair request is required!")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == 'New':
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

            if not rec.result:
                raise UserError("Please select the result before completing.")

            # 🔥 IMPORTANT (BRS FIX)
            rec.repair_request_id._check_request_approval()

            rec.state = 'approved'

            product = self.env['product.product'].search([], limit=1)
            if not product:
                raise UserError("Please create at least one product.")

            if rec.repair_request_id.repair_order_id:
                raise UserError("Repair Order already exists for this request!")

            repair_order = self.env['repair.order'].create({
                'name': rec.repair_request_id.name,
                'product_id': product.id,
                'partner_id': rec.driver_id.id,
                'repair_request_id': rec.repair_request_id.id,
                'repair_assistance_id': rec.id,
                'vehicle_id': rec.vehicle_id.id,
                'location': rec.location,
                'description': rec.repair_request_id.description,
                'photo': rec.repair_request_id.photo,
                'photo_filename': rec.repair_request_id.photo_filename,
                'labor_cost': rec.repair_request_id.estimated_labor_cost,
                'parts_cost': rec.repair_request_id.estimated_parts_cost,
                'assistance_type': rec.assistance_type,
                'service_provider': rec.service_provider,
                'eta': rec.eta,
                'assistance_notes': rec.notes,
            })

            rec.repair_order_id = repair_order.id
            rec.repair_request_id.repair_order_id = repair_order.id
            rec.repair_request_id.state = 'approved'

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
from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError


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

    vehicle_id = fields.Many2one('fleet.vehicle', required=True)
    driver_id = fields.Many2one('res.partner')

    location = fields.Char()
    description = fields.Text()

    # ========================
    # EXTENSION
    # ========================
    severity = fields.Selection([
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('critical', 'Critical')
    ], default='low')

    reported_time = fields.Datetime(default=fields.Datetime.now)
    photo = fields.Binary()
    photo_filename = fields.Char()

    is_emergency = fields.Boolean()
    emergency_justification = fields.Text("Emergency Justification")
    post_approved = fields.Boolean("Post Approved")
    is_accident = fields.Boolean(string="Accident Repair", tracking=True)

    accident_description = fields.Text(string="Accident Description", tracking=True)

    accident_date = fields.Date(string="Accident Date")

    accident_location = fields.Char(string="Accident Location")
 
    is_insurance = fields.Boolean(string="Insurance Claim", tracking=True)

    insurance_company = fields.Char(string="Insurance Company", tracking=True)

    claim_number = fields.Char(string="Claim Number", tracking=True)

    claim_status = fields.Selection([
    ('draft', 'Draft'),
    ('submitted', 'Submitted'),
    ('approved', 'Approved'),
    ('rejected', 'Rejected')
    ], default='draft', tracking=True)

    # ========================
    # COST
    # ========================
    estimated_labor_cost = fields.Float()
    estimated_parts_cost = fields.Float()

    total_estimated_cost = fields.Float(
        compute="_compute_total_cost", tracking=True,
        store=True
    )

    estimated_cost = fields.Float()

    # ========================
    # APPROVAL WORKFLOW
    # ========================
    approval_stage = fields.Selection(
        [
            ('auto', 'Auto Approved'),
            ('manager', 'Fleet Manager'),
            ('director', 'Logistics Director')
        ],
        tracking=True
    )

    approved_by = fields.Many2one('res.users')
    approved_date = fields.Datetime()

    approval_role = fields.Char(compute="_compute_approval_role")

    # ========================
    # DIAGNOSIS
    # ========================
    diagnosis_notes = fields.Text()
    technician_id = fields.Many2one('res.users', string="Technician", tracking=True)
    authorized_repairs = fields.Text("Authorized Repairs")
    scheduled_date = fields.Datetime("Scheduled Date")

    # ========================
    # STATE
    # ========================
    priority = fields.Selection([
        ('low', 'Low'),
        ('normal', 'Normal'),
        ('high', 'High'),
        ('emergency', 'Emergency')
    ], default='normal')

    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected')
    ], default='draft' , tracking=True)

    date_reported = fields.Datetime(default=fields.Datetime.now)

    repair_order_id = fields.Many2one('repair.order')

    assistance_ids = fields.One2many(
        'repair.assistance',
        'repair_request_id'
    )

    assistance_count = fields.Integer(compute="_compute_assistance_count")
    odometer = fields.Float()

    # ========================
    # ONCHANGE
    # ========================
    @api.onchange('severity')
    def _onchange_severity(self):
        for rec in self:
            if rec.severity == 'critical':
                rec.is_emergency = True
                rec.priority = 'emergency'

    @api.onchange('estimated_labor_cost', 'estimated_parts_cost')
    def _onchange_cost_auto_approval(self):
        for rec in self:
            cost = (rec.estimated_labor_cost or 0) + (rec.estimated_parts_cost or 0)

            if cost <= 500:
                rec.approval_stage = 'auto'
            elif cost <= 2000:
                rec.approval_stage = 'manager'
            else:
                rec.approval_stage = 'director'

    # ========================
    # COMPUTE
    # ========================
    @api.depends('estimated_labor_cost', 'estimated_parts_cost')
    def _compute_total_cost(self):
        for rec in self:
            rec.total_estimated_cost = rec.estimated_labor_cost + rec.estimated_parts_cost
            rec.estimated_cost = rec.total_estimated_cost

    def _compute_assistance_count(self):
        for rec in self:
            rec.assistance_count = len(rec.assistance_ids)

    def _compute_approval_role(self):
        for rec in self:
            if rec.approval_stage == 'auto':
                rec.approval_role = "Auto Approved"
            elif rec.approval_stage == 'manager':
                rec.approval_role = "Fleet Manager"
            elif rec.approval_stage == 'director':
                rec.approval_role = "Logistics Director"
            else:
                rec.approval_role = ""

    # ========================
    # APPROVAL LOGIC
    # ========================
    def _get_approval_stage(self):
        for rec in self:
            cost = rec.total_estimated_cost or 0

            if cost <= 500:
                rec.approval_stage = 'auto'
            elif cost <= 2000:
                rec.approval_stage = 'manager'
            else:
                rec.approval_stage = 'director'

    # ========================
    # VALIDATION
    # ========================
    @api.constrains('vehicle_id', 'description')
    def _check_required_fields(self):
        for rec in self:
            if not rec.vehicle_id:
                raise ValidationError("Vehicle is required!")
            if not rec.description:
                raise ValidationError("Issue description is required!")

    # ========================
    # CREATE
    # ========================
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('severity') == 'critical':
                vals['is_emergency'] = True
                vals['priority'] = 'emergency'

            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('repair.request') or 'New'

        return super().create(vals_list)

    # ========================
    # ACTIONS
    # ========================
    def action_submit(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError("Only draft requests can be submitted.")

            if rec.is_emergency:
                rec.approval_stage = 'director'
                rec.approved_by = self.env.user
                rec.approved_date = fields.Datetime.now()

                # FIX
                rec.state = 'approved'
                rec.message_post(body="Repair Request approved by Fleet Manager.")

                rec.action_approve()
                return

            rec._get_approval_stage()

            if rec.approval_stage == 'auto':
                rec.approved_by = self.env.user
                rec.approved_date = fields.Datetime.now()

                # FIX
                rec.state = 'approved'

                rec.action_approve()

            else:
                rec.state = 'submitted'
                rec.message_post(body="Repair Request submitted for approval.")

    # ========================
    # APPROVAL METHODS
    # ========================
    def action_manager_approve(self):
        if not self.env.user.has_group('rockinvest_repair.group_fleet_manager'):
            raise UserError("Only Fleet Manager can approve this request.")

        for rec in self:
            if rec.approval_stage != 'manager':
                raise UserError("Manager approval not required.")

            if rec.state != 'submitted':
                raise UserError("Request must be submitted first.")

            rec.approved_by = self.env.user
            rec.approved_date = fields.Datetime.now()
            rec.state = 'approved'
            rec.message_post(body="Repair Request approved by Fleet Manager.")
            rec.action_approve()

    def action_post_approve(self):
        for rec in self:
            if not rec.is_emergency:
                raise UserError("Not an emergency request.")

            rec.post_approved = True
            rec.approved_by = self.env.user
            rec.approved_date = fields.Datetime.now()

    def action_director_approve(self):
        if not self.env.user.has_group('rockinvest_repair.group_logistics_director'):
            raise UserError("Only Logistics Director can approve this request.")

        for rec in self:
            if rec.approval_stage != 'director':
                raise UserError("Director approval not required.")

            if rec.state != 'submitted':
                raise UserError("Request must be submitted first.")

            rec.approved_by = self.env.user
            rec.approved_date = fields.Datetime.now()
            rec.state = 'approved'
            rec.message_post(body="Repair Request approved by Logistics Director.")
            rec.action_approve()

    # ========================
    # GLOBAL CHECK
    # ========================
    def _check_request_approval(self):
        for rec in self:
            if rec.is_emergency:
                return
            if rec.state != 'approved':
                raise UserError("Repair Request must be approved before proceeding.")

    def action_approve(self):
        for rec in self:

            assistance = self.env['repair.assistance'].search([
                ('repair_request_id', '=', rec.id)
            ], limit=1)

            if assistance:
                rec.state = 'approved'
                continue

            if rec.repair_order_id:
                raise UserError("Repair Order already created!")

            if rec.estimated_labor_cost == 0 and rec.estimated_parts_cost == 0:
                raise UserError("Please fill cost estimation before approval")

            if not rec.description:
                raise UserError("Issue description is required")

            if not rec.diagnosis_notes:
                 raise UserError("Diagnosis must be completed before approval.")

            if not rec.technician_id:
                 raise UserError("Please assign a technician before approval.")

            product = self.env['product.product'].search([], limit=1)
            if not product:
                raise UserError("Please create at least one product")

            repair_order = self.env['repair.order'].create({
                'name': rec.name,
                'product_id': product.id,
                'partner_id': rec.driver_id.id,
                'repair_request_id': rec.id,
                'vehicle_id': rec.vehicle_id.id,
                'odometer': rec.odometer,
                'location': rec.location,
                'description': rec.description,
                'photo': rec.photo,
                'photo_filename': rec.photo_filename,
                'diagnosis_notes': rec.diagnosis_notes,
                'labor_cost': rec.estimated_labor_cost,
                'parts_cost': rec.estimated_parts_cost,
                'technician_id': rec.technician_id.id,
                'scheduled_date': rec.scheduled_date,
                'required_repairs': rec.authorized_repairs,
            })

            rec.repair_order_id = repair_order.id
            rec.state = 'approved'
            rec.message_post( body=f"Repair Order {repair_order.name} created.")

    def action_reject(self):
        for rec in self:
            rec.state = 'rejected'
            rec.message_post(body="Repair Request rejected.")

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

    def action_view_assistance(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Assistances',
            'res_model': 'repair.assistance',
            'view_mode': 'list,form',
            'domain': [('repair_request_id', '=', self.id)],
        }

    def write(self, vals):
        res = super().write(vals)
        if 'technician_id' in vals:
            for rec in self:
                if rec.technician_id:
                    rec.message_post(
                    body=f"👨‍🔧 Technician {rec.technician_id.name} assigned to this repair."
                    )

                    rec.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=rec.technician_id.id,
                    summary="New Repair Assigned",
                    note="You have been assigned a repair task."
                    )
        return res
    @api.onchange('vehicle_id')
    def _onchange_vehicle(self):
        for rec in self:
            if rec.vehicle_id and rec.vehicle_id.driver_id:
                rec.driver_id = rec.vehicle_id.driver_id
    
    @api.onchange('vehicle_id')
    def _onchange_vehicle(self):
        for rec in self:
            if rec.vehicle_id:
                rec.odometer = rec.vehicle_id.odometer
                if rec.vehicle_id.driver_id:
                rec.driver_id = rec.vehicle_id.driver_id
from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError


class RepairAssistance(models.Model):
    _name = 'repair.assistance'
    _description = 'Roadside Assistance Coordination'

    name = fields.Char(default="New", readonly=True, copy=False)

    # ========================
    # 🔗 LINK TO REPAIR REQUEST
    # ========================
    repair_request_id = fields.Many2one(
        'repair.request',
        string="Repair Request"
    )

    # ========================
    # 🔗 RELATED FIELDS
    # ========================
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
    # ASSISTANCE DETAILS
    # ========================
    assistance_type = fields.Selection([
        ('mobile', 'Mobile Repair Unit'),
        ('towing', 'Towing Service'),
    ], required=True)

    service_provider = fields.Char(string="Service Provider")

    eta = fields.Datetime(string="Estimated Arrival Time")

    notes = fields.Text(string="Notes")

    # ========================
    # RESULT
    # ========================
    result = fields.Selection([
        ('fixed', 'Fixed On Site'),
        ('towed', 'Sent to Workshop')
    ], string="Result")

    repair_order_id = fields.Many2one(
        'repair.order',
        string="Repair Order",
        readonly=True
    )

    # ========================
    # 🔘 SMART BUTTON COUNT
    # ========================
    repair_order_count = fields.Integer(
        compute="_compute_repair_order_count"
    )

    def _compute_repair_order_count(self):
        for rec in self:
            rec.repair_order_count = 1 if rec.repair_order_id else 0

    # ========================
    # STATUS
    # ========================
    state = fields.Selection([
        ('draft', 'Draft'),
        ('dispatched', 'Dispatched'),
        ('in_progress', 'In Progress'),
        ('approved', 'Completed'),
    ], default='draft')

    # ========================
    # 🔒 VALIDATION
    # ========================
    @api.constrains('assistance_type', 'repair_request_id')
    def _check_required_fields(self):
        for rec in self:
            if not rec.assistance_type:
                raise ValidationError("Assistance type is required!")
            if not rec.repair_request_id:
                raise ValidationError("Repair request is required!")

    # ========================
    # SEQUENCE (FIXED ONLY HERE ✅)
    # ========================
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # ✅ FIX: handle False, None, and "New"
            if not vals.get('name') or vals.get('name') == 'New':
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
    
     rec.repair_request_id._check_request_approval()

    def action_complete(self):
        for rec in self:

            if not rec.result:
                raise UserError("Please select the result before completing.")

            rec.state = 'approved'

            product = self.env['product.product'].search([], limit=1)
            if not product:
                raise UserError("Please create at least one product.")

            # ========================
            # FIXED
            # ========================
            if rec.result == 'fixed':

                if rec.repair_request_id.repair_order_id:
                    raise UserError("Repair Order already exists for this request!")

                repair_order = self.env['repair.order'].create({
                    'name': rec.repair_request_id.name,
                    'product_id': product.id,
                    'partner_id': rec.driver_id.id,
                    'repair_request_id': rec.repair_request_id.id,
                    'repair_assistance_id': rec.id,
                    'vehicle_id': rec.vehicle_id.id,
                    'location': rec.location,
                    'description': rec.repair_request_id.description,
                    'photo': rec.repair_request_id.photo,
                    'photo_filename': rec.repair_request_id.photo_filename,
                    'labor_cost': rec.repair_request_id.estimated_labor_cost,
                    'parts_cost': rec.repair_request_id.estimated_parts_cost,
                    'assistance_type': rec.assistance_type,
                    'service_provider': rec.service_provider,
                    'eta': rec.eta,
                    'assistance_notes': rec.notes,
                })

                try:
                    repair_order.action_repair_done()
                except:
                    repair_order.state = 'done'

                rec.repair_order_id = repair_order.id
                rec.repair_request_id.repair_order_id = repair_order.id
                rec.repair_request_id.state = 'approved'

            # ========================
            # TOWED
            # ========================
            elif rec.result == 'towed':

                if rec.repair_request_id.repair_order_id:
                    raise UserError("Repair Order already exists for this request!")

                repair_order = self.env['repair.order'].create({
                    'name': rec.repair_request_id.name,
                    'product_id': product.id,
                    'partner_id': rec.driver_id.id,
                    'repair_request_id': rec.repair_request_id.id,
                    'repair_assistance_id': rec.id,
                    'vehicle_id': rec.vehicle_id.id,
                    'location': rec.location,
                    'description': rec.repair_request_id.description,
                    'photo': rec.repair_request_id.photo,
                    'photo_filename': rec.repair_request_id.photo_filename,
                    'labor_cost': rec.repair_request_id.estimated_labor_cost,
                    'parts_cost': rec.repair_request_id.estimated_parts_cost,
                    'assistance_type': rec.assistance_type,
                    'service_provider': rec.service_provider,
                    'eta': rec.eta,
                    'assistance_notes': rec.notes,
                })

                rec.repair_order_id = repair_order.id
                rec.repair_request_id.repair_order_id = repair_order.id
                rec.repair_request_id.state = 'approved'

    # ========================
    # 🔘 SMART BUTTON ACTION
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
from odoo import models, fields, api
from odoo.exceptions import UserError
class RepairOrder(models.Model):
    _inherit = ['repair.order','mail.thread', 'mail.activity.mixin']

    # ========================
    # 🔗 LINK TO REQUEST
    # ========================
    repair_request_id = fields.Many2one(
        'repair.request',
        string="Repair Request",
        readonly=True
    )

    # ========================
    # 🔗 LINK TO ASSISTANCE
    # ========================
    repair_assistance_id = fields.Many2one(
        'repair.assistance',
        string="Assistance",
        readonly=True
    )

    purchase_order_id = fields.Many2one(
        'purchase.order',
        string="Purchase Order",
        readonly=True
    )

    purchase_state = fields.Selection(
        related='purchase_order_id.state',
        string="Purchase Status",
        store=True
    )

    time_log_ids = fields.One2many(
        'repair.time.log',
        'repair_id',
        string="Time Logs"
    )
    approval_reason = fields.Char(
        string="Approval Reason",
        compute="_compute_approval_reason",
        store=True
    )
    driver_id = fields.Many2one(
        'res.partner',
        related='repair_request_id.driver_id',
        store=True,
        string="Driver",
        readonly=True
    )
    is_warranty = fields.Boolean(string="Under Warranty", tracking=True)

    warranty_provider = fields.Char(string="Warranty Provider", tracking=True)

    warranty_expiry_date = fields.Date(string="Warranty Expiry Date")
    technician_id = fields.Many2one(
        'res.users',
        string="Technician",
        related='repair_request_id.technician_id',
        store=True,
        tracking=True
    )
    odometer = fields.Float(string="Odometer")
    vehicle_history_count = fields.Integer(
        compute="_compute_vehicle_history"
    )

    # ========================
    # BREAKDOWN INFO
    # ========================
    vehicle_id = fields.Many2one('fleet.vehicle', string="Vehicle", readonly=True)
    location = fields.Char(string="Breakdown Location", readonly=True)
    description = fields.Text(string="Issue Description", readonly=True)

    photo = fields.Binary(string="Breakdown Photo", readonly=True)
    photo_filename = fields.Char()

    scheduled_date = fields.Datetime(string="Scheduled Date", tracking=True)
    required_repairs = fields.Text("Authorized Repairs")

    # ========================
    # ASSISTANCE INFO
    # ========================
    assistance_type = fields.Selection([
        ('mobile', 'Mobile Repair Unit'),
        ('towing', 'Towing Service'),
    ], string="Assistance Type", readonly=True)

    service_provider = fields.Char(string="Service Provider", readonly=True)
    eta = fields.Datetime(string="Estimated Arrival Time", readonly=True)
    assistance_notes = fields.Text(string="Assistance Notes", readonly=True)

    # ========================
    # DIAGNOSIS
    # ========================
    diagnosis_notes = fields.Text(string="Diagnosis Notes" , tracking=True)
    diagnosis_result = fields.Text("Diagnostic Result" , tracking=True)
    root_cause = fields.Text("Root Cause Analysis" , tracking=True)

    estimated_parts = fields.Float("Estimated Parts Cost", store=True)
    estimated_labor_hours = fields.Float("Estimated Labor Hours", store=True)

    diagnosis_completed = fields.Boolean("Diagnosis Completed")

    cost_variance = fields.Float(
        string="Cost Variance",
        compute="_compute_cost_variance",
        store=True
    )
    repair_start_time = fields.Datetime("Repair Start Time", readonly=True, tracking=True)
    repair_end_time = fields.Datetime("Repair End Time", readonly=True, tracking=True)

    total_repair_duration = fields.Float(
        string="Repair Duration (Hours)",
        compute="_compute_repair_duration",
        store=True
    )
    sla_status = fields.Selection([
        ('on_time', 'On Time'),
        ('late', 'Delayed')
    ], compute="_compute_sla_status", store=True, tracking=True)

    # ========================
    # APPROVAL
    # ========================
    diagnosis_requires_approval = fields.Boolean("Requires Approval")

    diagnosis_approval_state = fields.Selection([
        ('draft', 'Draft'),
        ('waiting', 'Waiting Approval'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected')
    ], default='draft', string="Diagnosis Approval Status" , tracking=True)

    diagnosis_approved_by = fields.Many2one('res.users', string="Approved By")
    diagnosis_approved_date = fields.Datetime(string="Approved Date")

    # ========================
    # COST
    # ========================
    labor_cost = fields.Float(
        string="Labor Cost",
        compute="_compute_labor_cost",
        store=True
    )

    parts_cost = fields.Float(string="Parts Cost" , tracking=True)

    actual_labor_hours = fields.Float(
        string="Actual Labor Hours",
        compute="_compute_labor_cost",
        store=True
    )

    labor_rate = fields.Float(default=10)

    total_cost = fields.Float(
        string="Total Cost",
        compute="_compute_total_cost",
        store=True ,tracking=True

    )
    workload_count = fields.Integer(
        string="Technician Workload",
        compute="_compute_workload_count", store=True
    )

    # ========================

    # ========================
    def action_repair_done(self):
        for rec in self:
            rec._check_diagnosis_approval()
            rec._check_completion_requirements()
            rec.repair_end_time = fields.Datetime.now()
        return super().action_repair_done()

    # ========================
    # CREATE OVERRIDE
    # ========================
    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)

        for rec in records:
            if rec.repair_request_id:
                request = self.env['repair.request'].browse(rec.repair_request_id.id)
                request._check_request_approval()

            # ✅ Activity: Start Diagnosis
            if rec.technician_id:
                rec.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=rec.technician_id.id,
                    summary="Start Diagnosis",
                    note="Repair Order Created.\n\nNext Step:\n➡ Perform diagnosis."
                )

        return records

    def _compute_workload_count(self):
        for rec in self:
            if rec.technician_id:
                rec.workload_count = self.env['repair.order'].search_count([
                    ('technician_id', '=', rec.technician_id.id),
                    ('state', 'not in', ['done', 'cancel'])
                ])
            else:
                rec.workload_count = 0

    @api.depends('scheduled_date', 'repair_end_time')
    def _compute_sla_status(self):
        for rec in self:
            if rec.scheduled_date and rec.repair_end_time:
                if rec.repair_end_time <= rec.scheduled_date:
                    rec.sla_status = 'on_time'
                else:
                    rec.sla_status = 'late'
                
                    rec.message_post(body="Repair is delayed (SLA exceeded).")
            else:
                rec.sla_status = False

    # ========================
    # COMPUTE LABOR COST
    # ========================
    @api.depends('estimated_parts', 'estimated_labor_hours', 'repair_request_id.total_estimated_cost')
    def _compute_approval_reason(self):
        for rec in self:
            reason = ""
            if rec.diagnosis_requires_approval:
                reason = "Diagnosis differs from initial estimate"
            if rec.total_cost > rec.repair_request_id.total_estimated_cost * 1.2:
                reason = "Cost exceeds approved estimate by more than 20%"
            rec.approval_reason = reason

    @api.depends('time_log_ids.hours', 'labor_rate')
    def _compute_labor_cost(self):
        for rec in self:
            total_hours = sum(rec.time_log_ids.mapped('hours'))
            rec.actual_labor_hours = total_hours
            rec.labor_cost = total_hours * rec.labor_rate

    @api.depends( 'labor_cost', 'parts_cost', 'is_warranty')
    def _compute_total_cost(self):
        for rec in self:
            if rec.is_warranty:
                rec.total_cost = 0
            else:
                rec.total_cost = rec.labor_cost + rec.parts_cost

    @api.depends('total_cost', 'repair_request_id.total_estimated_cost')
    def _compute_cost_variance(self):
        for rec in self:
            estimated = rec.repair_request_id.total_estimated_cost or 0
            rec.cost_variance = rec.total_cost - estimated
        
    @api.depends('repair_start_time', 'repair_end_time')
    def _compute_repair_duration(self):
        for rec in self:
            if rec.repair_start_time and rec.repair_end_time:
                delta = rec.repair_end_time - rec.repair_start_time
                rec.total_repair_duration = delta.total_seconds() / 3600
            else:
                rec.total_repair_duration = 0

    # ========================
    # COST OVERRUN CHECK
    # ========================
    def check_cost_overrun(self):
        for rec in self:
            if rec.repair_request_id and rec.total_cost > rec.repair_request_id.total_estimated_cost * 1.2:
                raise UserError("Repair cost exceeded estimate by more than 20%. Approval required.")

    # ========================
    # VALIDATION
    # ========================
    def _check_diagnosis_approval(self):
        for rec in self:
            if rec.diagnosis_requires_approval and rec.diagnosis_approval_state != 'approved':
                raise UserError(
                    "You cannot proceed.\n\n"
                    "Diagnosis must be approved by Logistics Director first."
                )

    # ========================
    # ONCHANGE
    # ========================
    @api.onchange('estimated_parts', 'estimated_labor_hours')
    def _onchange_trigger_approval(self):
        for rec in self:
            if rec.repair_request_id:
                if rec.estimated_parts != rec.repair_request_id.estimated_parts_cost or \
                   rec.estimated_labor_hours != rec.repair_request_id.estimated_labor_cost:

                    rec.diagnosis_requires_approval = True

                    if rec.diagnosis_approval_state == 'draft':
                        rec.diagnosis_approval_state = 'waiting'

    # ========================
    # WRITE BLOCK + ACTIVITY
    # ========================
    def write(self, vals):
        res = super().write(vals)
        if 'state' in vals and vals['state'] == 'under_repair':
            for rec in self:
                if not rec.repair_start_time:
                    rec.repair_start_time = fields.Datetime.now()
                if 'state' in vals:
                    for rec in self:
                        if rec.diagnosis_requires_approval and rec.diagnosis_approval_state != 'approved':
                            raise UserError(
                    "You cannot change status.\n\n"
                    "Diagnosis must be approved by Logistics Director."
                )
                if 'estimated_parts' in vals or 'estimated_labor_hours' in vals:
                    for rec in self:
                        rec.diagnosis_requires_approval = True
                        rec.message_post(body=" Diagnosis submitted for approval.")

                        rec.diagnosis_approval_state = 'waiting'

   
                if vals.get('diagnosis_requires_approval'):
                    logistics_group = self.env.ref('rockinvest_repair.group_logistics_director')
                    
                    for rec in self:
                        rec.activity_feedback(['mail.mail_activity_data_todo'])
                        
                        for user in logistics_group.users_ids:
                            rec.activity_schedule(
                                'mail.mail_activity_data_todo',
                                user_id=user.id,
                                summary="Diagnosis Approval Required",
                                note="Diagnosis updated.\n\nNext Step:\n➡ Approve diagnosis."
                            )
        return res
    

    def action_start_repair(self):
        for rec in self:
            if not rec.technician_id:
                raise UserError("Assign technician first.")
            rec._check_diagnosis_approval()
            rec.check_cost_overrun()
            
            for line in rec.move_ids:
                if line.product_id.free_qty < line.product_uom_qty:
                    raise UserError(
                        f"Not enough stock for {line.product_id.name}"
                    )
        res = super().action_start_repair()
        for rec in self:
            if not rec.repair_start_time:
                rec.repair_start_time = fields.Datetime.now()

        return res

    def action_check_availability(self):
        for rec in self:
            unavailable = []
            for line in rec.move_ids:
                if line.product_id.free_qty < line.product_uom_qty:
                    unavailable.append(line.product_id.name)
            if unavailable:
                raise UserError(
                    "Not enough stock for:\n" + "\n".join(unavailable)
                )

    # ========================
    # APPROVAL ACTIONS
    # ========================
    def action_approve_diagnosis(self):
        for rec in self:
            if not self.env.user.has_group('rockinvest_repair.group_logistics_director'):
                raise UserError("Only Logistics Director can approve diagnosis!")

            rec.write({
                'diagnosis_approval_state': 'approved',
                'diagnosis_approved_by': self.env.user.id,
                'diagnosis_approved_date': fields.Datetime.now()
            })
            rec.message_post(body="Diagnosis approved by Logistics Director."
            )


            rec.activity_feedback(['mail.mail_activity_data_todo'])

            if rec.technician_id:
                rec.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=rec.technician_id.id,
                    summary="Start Repair",
                    note="Diagnosis approved.\n\nNext Step:\n➡ Start repair."
                )

    def action_reject_diagnosis(self):
        for rec in self:
            rec.write({'diagnosis_approval_state': 'rejected'})
            rec.activity_feedback(['mail.mail_activity_data_todo'])
            rec.message_post( body="Diagnosis rejected by Logistics Director."
       )

    # ========================
    # ACTIONS
    # ========================
    def action_confirm(self):
        self._check_diagnosis_approval()
        res = super().action_confirm()
        for rec in self:
            if not rec.technician_id:
                raise UserError("You must assign a technician before confirming repair.")
            rec.check_cost_overrun()
            rec.action_assign()
            rec.activity_feedback(['mail.mail_activity_data_todo'])
            rec.message_post(body="Repair confirmed and stock reserved.")
        return res
        
    def action_cancel(self):
        self._check_diagnosis_approval()
        return super().action_cancel()

    def action_create_quotation(self):
        self._check_diagnosis_approval()
        return super().action_create_quotation()

    # ========================
    # STAGES
    # ========================
    def action_set_waiting_parts(self):
        for rec in self:
            rec._check_diagnosis_approval()
            procurement_group = self.env.ref('purchase.group_purchase_user')

            for user in procurement_group.user_ids:
                rec.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=user.id,
                summary="Procure Parts",
                note="Repair waiting for parts.\n\nNext Step:\n➡ Procure required parts."
                )

    # ========================
    # PURCHASE
    # ========================
    def action_request_parts(self):
        for rec in self:
            if not rec.move_ids:
                raise UserError("Add parts before requesting.")
            supplier = self.env['res.partner'].search([], limit=1)
            po = self.env['purchase.order'].create({
                'partner_id': supplier.id,'origin': rec.name,
            })

            has_lines = False

            for line in rec.move_ids:
                product = line.product_id
                available = product.free_qty
                needed = line.product_uom_qty
                if available >= needed:
                    continue
                missing_qty = needed - available
                self.env['purchase.order.line'].create({
                    'order_id': po.id,
                    'product_id': product.id,
                    'product_qty': missing_qty,
                    'price_unit': product.standard_price,
                    'name': product.name,
                })
                has_lines = True
            if not has_lines:
                raise UserError("All parts are available. No need to create Purchase Order.")
            rec.purchase_order_id = po.id
            rec.update_parts_cost_from_po()

            rec.message_post(
            body=f"Purchase Order {po.name} created for missing parts."
            )

            return {
                'type': 'ir.actions.act_window',
                'res_model': 'purchase.order',
                'view_mode': 'form',
                'res_id': po.id,
            }
    def update_parts_cost_from_po(self):
        for rec in self:
            if not rec.purchase_order_id:
                continue

            total = 0
            for line in rec.purchase_order_id.order_line:
                total += line.price_subtotal

            rec.parts_cost = total

    def _check_sla_delay(self):
        for rec in self:
            if rec.sla_status == 'late':
                rec.message_post(
                body=" Repair is delayed (SLA exceeded)."
                )
                if rec.technician_id:
                    rec.activity_schedule(
                        'mail.mail_activity_data_todo',
                        user_id=rec.technician_id.id,
                        summary="Repair Delayed",
                        note="This repair exceeded the scheduled time."
                    )

    def action_repair_done(self):
        for rec in self:
            rec._check_diagnosis_approval()
            rec._check_completion_requirements()
            rec.repair_end_time = fields.Datetime.now()

        res = super().action_repair_done()

        for rec in self:
        # ✅ Existing message
            rec.message_post(body="Repair successfully completed.")

        
            rec._check_sla_delay()

        
            if rec.repair_request_id and rec.repair_request_id.create_uid:
                rec.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=rec.repair_request_id.create_uid.id,
                    summary="Repair Completed",
                    note="Repair has been completed successfully."
                )

        
            rec.message_post(body="Notifications sent.")

        return res

    def _check_completion_requirements(self):
        for rec in self:

            if not rec.diagnosis_notes:
                raise UserError("You cannot complete repair.\n\nDiagnosis notes are missing.")
                
            if not rec.technician_id:
                 raise UserError("You cannot complete repair.\n\nTechnician is not assigned.")

            if not rec.time_log_ids:
                raise UserError("You cannot complete repair.\n\nNo work has been logged.")

            if rec.total_cost <= 0:
                raise UserError("You cannot complete repair.\n\nTotal cost must be greater than 0.")

            if rec.diagnosis_requires_approval and rec.diagnosis_approval_state != 'approved':
                raise UserError("Diagnosis must be approved before completing repair.")

    # ========================
    # DISPLAY NAME
    # ========================
    def name_get(self):
        result = []
        for rec in self:
            name = rec.name
            if rec.vehicle_id:
                name = f"{rec.name} - {rec.vehicle_id.name}"
            result.append((rec.id, name))
        return result


    def _compute_vehicle_history(self):
        for rec in self:
            rec.vehicle_history_count = self.search_count([
            ('vehicle_id', '=', rec.vehicle_id.id)
        ])

    def action_view_vehicle_history(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Vehicle Repairs',
            'res_model': 'repair.order',
            'view_mode': 'list,form',
            'domain': [('vehicle_id', '=', self.vehicle_id.id)],
        }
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
from odoo import models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def button_validate(self):
        res = super().button_validate()

        for picking in self:
            for move in picking.move_ids:
                purchase_line = move.purchase_line_id

                if purchase_line:
                    po = purchase_line.order_id

                    repair = self.env['repair.order'].search([
                        ('purchase_order_id', '=', po.id)
                    ], limit=1)

                    if repair:
                       
                        repair.update_parts_cost_from_po()

                        repair.action_assign()

                        repair.message_post(
                            body="Stock received and automatically assigned to repair."
                        )

        return res