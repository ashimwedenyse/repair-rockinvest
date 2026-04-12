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
            rec.state = 'confirmed'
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
            rec.check_cost_overrun()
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