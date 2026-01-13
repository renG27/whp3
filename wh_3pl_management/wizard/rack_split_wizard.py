from odoo import models, fields, api, _
from odoo.exceptions import UserError

class RackSplitWizard(models.TransientModel):
    _name = 'rack.split.wizard'
    _description = 'Split Placement Line Wizard'

    line_id = fields.Many2one('rack.placement.line', string="Line to Split", required=True)
    current_qty = fields.Float(string="Current Qty", readonly=True)
    split_qty = fields.Float(string="Qty to Split (New Line)", required=True)

    def action_confirm_split(self):
        self.ensure_one()
        if self.split_qty <= 0:
            raise UserError(_("Split Qty must be greater than 0."))
        if self.split_qty >= self.current_qty:
            raise UserError(_("Split Qty cannot be equal or greater than Current Qty."))

        original_line = self.line_id
        
        # 1. Update baris lama (Sisa)
        remaining_qty = self.current_qty - self.split_qty
        original_line.write({'qty_to_place': remaining_qty})
        
        # 2. Buat baris baru (Split)
        # Kita kosongkan actual_bin_id agar user memilih ulang
        self.env['rack.placement.line'].create({
            'batch_id': original_line.batch_id.id,
            'product_id': original_line.product_id.id,
            'uom_id': original_line.uom_id.id,
            'qty_original': 0, # Penanda ini hasil split
            'qty_to_place': self.split_qty,
            'suggested_bin_id': False, # Tidak ada saran sistem
            'actual_bin_id': False,    # User pilih sendiri
            'reason': 'Split from original line',
        })
        
        return {'type': 'ir.actions.act_window_close'}