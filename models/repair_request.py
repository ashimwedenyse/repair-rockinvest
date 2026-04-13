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
    photo = fields.Binary(string="Photo", required=True)
    photo_filename = fields.Char(string="Photo Filename")

    is_emergency = fields.Boolean()
    emergency_justification = fields.Text("Emergency Justification")
    #post_approved = fields.Boolean("Post Approved")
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
        
            ('manager', 'Fleet Manager'),
            ('director', 'Logistics Director'),
            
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

            if cost <= 2000:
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
            if rec.approval_stage == 'manager':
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

            if cost <= 2000:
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
                continue

            rec._get_approval_stage()
            rec.state = 'submitted'
            rec.message_post(body="Repair Request submitted for approval.")
            rec._notify_approvers()

    # ========================
    # APPROVAL METHODS
    # ========================
    def action_manager_approve(self):
        if not self.env.user.has_group('rockinvest_repair.group_fleet_manager'):
            raise UserError("Only Fleet Manager can approve this request.")
        for rec in self:
            if rec.state != 'submitted':
                raise UserError("Request must be submitted first.")
            rec.approved_by = self.env.user
            rec.approved_date = fields.Datetime.now()
            rec.state = 'approved'

        #  chatter message
            rec.message_post(body=" Approved by Fleet Manager.")

        #  notify Logistics Director + Managing Director
            message = f"""
    <b>Fleet Manager Approved</b><br/><br/>
    Request: {rec.name}<br/>
    Vehicle: {rec.vehicle_id.name}<br/>
    Cost: {rec.total_estimated_cost}
    """
            rec._notify_group(
                'rockinvest_repair.group_logistics_director',
                "Fleet Approved Repair Request",
                message
            )
            rec._notify_group(
                'rockinvest_repair.group_managing_director',  
                "Fleet Approved Repair Request",
                 message
            )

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
            if rec.state != 'submitted':
                raise UserError("Request must be submitted first.")
            rec.approved_by = self.env.user
            rec.approved_date = fields.Datetime.now()
            rec.state = 'approved'

        #  chatter message
            rec.message_post(body=" Approved by Logistics Director.")

        #  notify Fleet Manager + Managing Director
            message = f"""
    <b>Logistics Director Approved</b><br/><br/>
    Request: {rec.name}<br/>
    Vehicle: {rec.vehicle_id.name}<br/>
    Cost: {rec.total_estimated_cost}
    """

            rec._notify_group(
                'rockinvest_repair.group_fleet_manager',
                "Director Approved Repair Request",
                message
            )

        rec._notify_group(
            'rockinvest_repair.group_managing_director',  
            "Director Approved Repair Request",
            message
        )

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
    
    def _notify_approvers(self):
        for rec in self:
            if rec.total_estimated_cost <= 2000:
                rec._notify_group(
                    'rockinvest_repair.group_fleet_manager',
                    "Repair Request Approval",
                    f"""
    <b>Approval Required - Fleet Manager</b><br/><br/>
    Request: {rec.name}<br/>
    Vehicle: {rec.vehicle_id.name}<br/>
    Cost: {rec.total_estimated_cost}
    """
    )
            else:
                rec._notify_group(
                    'rockinvest_repair.group_logistics_director',
                    "Repair Request Approval",
                    f"""
    <b>Approval Required - Logistics Director</b><br/><br/>
    Request: {rec.name}<br/>
    Vehicle: {rec.vehicle_id.name}<br/>
    Cost: {rec.total_estimated_cost}
    """
            )
    def _notify_group(self, group_xml, subject, message):
        group = self.env.ref(group_xml)
        users = group.user_ids
        partners = users.mapped('partner_id')
        self.message_subscribe(partner_ids=partners.ids)
        for user in users:
            self.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=user.id,
                summary=subject,
                note=message
            )
        self.message_post(
            body=message,
            message_type='comment',
            subtype_xmlid='mail.mt_comment',     
        )