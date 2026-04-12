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