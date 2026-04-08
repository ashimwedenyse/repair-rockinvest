from odoo import models, fields, api
from odoo.exceptions import UserError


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
    # STATUS
    # ========================
    state = fields.Selection([
        ('draft', 'Draft'),
        ('dispatched', 'Dispatched'),
        ('in_progress', 'In Progress'),
        ('approved', 'Completed'),
    ], default='draft')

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

            if not rec.result:
                raise UserError("Please select the result before completing.")

            rec.state = 'approved'

            # ========================
            # 🔧 COMMON PRODUCT CHECK
            # ========================
            product = self.env['product.product'].search([], limit=1)
            if not product:
                raise UserError("Please create at least one product.")

            # ========================
            # ✅ FIXED ON SITE → CREATE + AUTO COMPLETE
            # ========================
            if rec.result == 'fixed':

                if rec.repair_request_id.repair_order_id:
                    raise UserError("Repair Order already exists for this request!")

                repair_order = self.env['repair.order'].create({
                    'name': rec.repair_request_id.name,
                    'product_id': product.id,
                    'partner_id': rec.driver_id.id,

                    # 🔗 LINKS
                    'repair_request_id': rec.repair_request_id.id,
                    'repair_assistance_id': rec.id,

                    # 🔧 REQUEST DATA
                    'vehicle_id': rec.vehicle_id.id,
                    'location': rec.location,
                    'description': rec.repair_request_id.description,
                    'photo': rec.repair_request_id.photo,
                    'photo_filename': rec.repair_request_id.photo_filename,
                    'labor_cost': rec.repair_request_id.estimated_labor_cost,
                    'parts_cost': rec.repair_request_id.estimated_parts_cost,

                    # 🚑 ASSISTANCE DATA
                    'assistance_type': rec.assistance_type,
                    'service_provider': rec.service_provider,
                    'eta': rec.eta,
                    'assistance_notes': rec.notes,
                })

                # 🔥 AUTO MARK AS REPAIRED
                try:
                    repair_order.action_repair_done()
                except:
                    repair_order.state = 'done'

                # 🔗 LINK BACK
                rec.repair_order_id = repair_order.id
                rec.repair_request_id.repair_order_id = repair_order.id
                rec.repair_request_id.state = 'approved'

            # ========================
            # 🚚 TOWED → NORMAL REPAIR FLOW
            # ========================
            elif rec.result == 'towed':

                if rec.repair_request_id.repair_order_id:
                    raise UserError("Repair Order already exists for this request!")

                repair_order = self.env['repair.order'].create({
                    'name': rec.repair_request_id.name,
                    'product_id': product.id,
                    'partner_id': rec.driver_id.id,

                    # 🔗 LINKS
                    'repair_request_id': rec.repair_request_id.id,
                    'repair_assistance_id': rec.id,

                    # 🔧 REQUEST DATA
                    'vehicle_id': rec.vehicle_id.id,
                    'location': rec.location,
                    'description': rec.repair_request_id.description,
                    'photo': rec.repair_request_id.photo,
                    'photo_filename': rec.repair_request_id.photo_filename,
                    'labor_cost': rec.repair_request_id.estimated_labor_cost,
                    'parts_cost': rec.repair_request_id.estimated_parts_cost,

                    # 🚑 ASSISTANCE DATA
                    'assistance_type': rec.assistance_type,
                    'service_provider': rec.service_provider,
                    'eta': rec.eta,
                    'assistance_notes': rec.notes,
                })

                # 🔗 LINK BACK
                rec.repair_order_id = repair_order.id
                rec.repair_request_id.repair_order_id = repair_order.id
                rec.repair_request_id.state = 'approved'