# Copyright 2026 Therp BV <https://therp.nl>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _get_qty_procurement(self, previous_product_uom_qty=False):
        """For a kit not shipped to a customer location, trust the quantity
        passed in previous_product_uom_qty.

        sale_mrp computes the procured quantity of a kit from its component
        moves, but only counts moves that end in a customer location. A kit
        sold to another company of the database ships to the inter-company
        transit location and counts as 0, so core would procure it again
        right after sale_stock_reference_by_line procured it.
        previous_product_uom_qty holds the quantity just procured on
        confirmation, or the previous quantity on a quantity change, so only
        the difference gets procured. All other lines keep sale_mrp's count.
        """
        self.ensure_one()
        if (
            previous_product_uom_qty
            and self.id in previous_product_uom_qty
            and self._is_kit_not_shipped_to_customer()
        ):
            return previous_product_uom_qty[self.id]
        return super()._get_qty_procurement(
            previous_product_uom_qty=previous_product_uom_qty
        )

    def _is_kit_not_shipped_to_customer(self):
        self.ensure_one()
        moves = self.move_ids.filtered(
            lambda m: m.state != "cancel" and not m.origin_returned_move_id
        )
        if not moves or any(
            (m.location_final_id or m.location_dest_id).usage == "customer"
            for m in moves
        ):
            return False
        bom = (
            self.env["mrp.bom"]
            .sudo()
            ._bom_find(
                self.product_id, bom_type="phantom", company_id=self.company_id.id
            )
        )
        return bool(bom[self.product_id])
