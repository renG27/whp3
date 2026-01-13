from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class StockMove(models.Model):
    _inherit = 'stock.move'

    @api.constrains('location_dest_id')
    def _check_destination_is_not_rack(self):
        for move in self:
            # Jika Lokasi Tujuan adalah RAK (x_is_rack=True)
            if move.location_dest_id.x_is_rack:
                raise ValidationError(_(
                    "OPERATION BLOCKED:\n"
                    "You cannot move items directly to Rack '%s'.\n"
                    "Please select a specific BIN inside this Rack."
                ) % move.location_dest_id.display_name)