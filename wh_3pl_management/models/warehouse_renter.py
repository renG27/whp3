from odoo import models, fields, api

class WarehouseRenter(models.Model):
    _name = 'warehouse.renter'
    _description = 'Renter Profile (3PL Contract)'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    partner_id = fields.Many2one('res.partner', string="Corporate Entity", required=True, 
                                 domain="[('is_company', '=', True)]", tracking=True)
    
    name = fields.Char(related='partner_id.name', store=True)
    code = fields.Char(string="Contract Code", required=True, default="New", tracking=True)
    
    # --- UPDATE: Ganti jadi Rack Count ---
    rented_rack_count = fields.Integer(compute='_compute_dashboard', string="Rented Racks")
    total_stored_qty = fields.Float(compute='_compute_dashboard', string="Total Items Stored")

    def _compute_dashboard(self):
        for rec in self:
            # 1. Hitung RAK (Parent) milik Renter
            racks = self.env['stock.location'].search([
                ('x_renter_id', '=', rec.partner_id.id),
                ('x_is_rack', '=', True) # Hanya hitung Induk
            ])
            rec.rented_rack_count = len(racks)

            # 2. Hitung Stok (Tetap sama)
            quants = self.env['stock.quant'].search([
                ('owner_id', '=', rec.partner_id.id),
                ('location_id.usage', '=', 'internal')
            ])
            rec.total_stored_qty = sum(quants.mapped('quantity'))
            
    # Action buat Smart Button: Buka List Rak
    def action_view_racks(self):
        # 1. Ambil ID dari Tree View khusus yang baru kita update di XML
        tree_view = self.env.ref('wh_3pl_management.view_location_tree_3pl')
        
        return {
            'name': 'Rented Racks',
            'type': 'ir.actions.act_window',
            'res_model': 'stock.location',
            # 2. PAKSA pakai view tersebut
            'views': [(tree_view.id, 'tree'), (False, 'form')],
            'view_mode': 'tree,form',
            # 3. Filter Data
            'domain': [('x_is_rack', '=', True), ('x_renter_id', '=', self.partner_id.id)],
            # 4. Matikan tombol Create di pojok kiri atas (Double protection)
            'context': {'create': False, 'edit': False} 
        }
        
    # Action buat Smart Button: Buka List Barang
    def action_view_stock(self):
        return {
            'name': 'Stored Items',
            'type': 'ir.actions.act_window',
            'res_model': 'stock.quant',
            'view_mode': 'tree,form',
            # Filter hanya Barang milik dia
            'domain': [('owner_id', '=', self.partner_id.id), ('location_id.usage', '=', 'internal')],
            'context': {'search_default_internal_loc': 1}
        }