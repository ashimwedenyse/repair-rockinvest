from odoo import models, fields, api


class RepairOrder(models.Model):
    _inherit = 'repair.order'

    # ========================
    # 🔗 LINK TO REQUEST
    # ========================
    repair_request_id = fields.Many2one(
        'repair.request',
        string="Repair Request",
        readonly=True
    )

    # ========================
    # 🔗 LINK TO ASSISTANCE (NEW ✅)
    # ========================
    repair_assistance_id = fields.Many2one(
        'repair.assistance',
        string="Assistance",
        readonly=True
    )

    # ========================
    # BREAKDOWN INFO
    # ========================
    vehicle_id = fields.Many2one(
        'fleet.vehicle',
        string="Vehicle",
        readonly=True
    )

    location = fields.Char(
        string="Breakdown Location",
        readonly=True
    )

    description = fields.Text(
        string="Issue Description",
        readonly=True
    )

    photo = fields.Binary(
        string="Breakdown Photo",
        readonly=True
    )

    photo_filename = fields.Char()

    # ========================
    # 🚑 ASSISTANCE INFO (NEW ✅)
    # ========================
    assistance_type = fields.Selection([
        ('mobile', 'Mobile Repair Unit'),
        ('towing', 'Towing Service'),
    ], string="Assistance Type", readonly=True)

    service_provider = fields.Char(
        string="Service Provider",
        readonly=True
    )

    eta = fields.Datetime(
        string="Estimated Arrival Time",
        readonly=True
    )

    assistance_notes = fields.Text(
        string="Assistance Notes",
        readonly=True
    )

    # ========================
    # DIAGNOSIS (Editable)
    # ========================
    diagnosis_notes = fields.Text(
        string="Diagnosis Notes"
    )

    # ========================
    # COST TRACKING
    # ========================
    labor_cost = fields.Float(string="Labor Cost")
    parts_cost = fields.Float(string="Parts Cost")

    total_cost = fields.Float(
        string="Total Cost",
        compute="_compute_total_cost",
        store=True
    )

    @api.depends('labor_cost', 'parts_cost')
    def _compute_total_cost(self):
        for rec in self:
            rec.total_cost = rec.labor_cost + rec.parts_cost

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