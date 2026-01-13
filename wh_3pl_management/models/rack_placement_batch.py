from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

class RackPlacementBatch(models.Model):
    _name = 'rack.placement.batch'
    _description = 'Placement Batch (Docking to Rack)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default=lambda self: _('New'))
    
    # --- Header Inputs ---
    renter_id = fields.Many2one('res.partner', string='Renter', required=True, tracking=True, domain="[('is_company','=',True)]")
    date = fields.Datetime(string='Date', default=fields.Datetime.now, tracking=True)
    
    picking_ids = fields.Many2many(
        'stock.picking', 
        string='Receipts (WH/IN)',
        domain="[('owner_id', '=', renter_id), ('picking_type_code', '=', 'incoming'), ('state', '=', 'done')]",
        help="Pilih dokumen penerimaan yang barangnya masih di Docking."
    )

    # --- State Pipeline (Update: Tambah Cancel) ---
    state = fields.Selection([
        ('draft', 'Draft'),
        ('process', 'In Progress'),        # Saat Operator kerja
        ('approval', 'Waiting Approval'),  # Saat diajukan ke Manager
        ('done', 'Done'),
        ('cancel', 'Cancelled')
    ], string='Status', default='draft', tracking=True, index=True)

    line_ids = fields.One2many('rack.placement.line', 'batch_id', string='Placement Lines')

    # --- 1. Logic: Generate Suggestions ---
    def action_generate_suggestion(self):
        self.ensure_one()
        if not self.picking_ids:
            raise UserError(_("Please select at least one Receipt (WH/IN) to process."))

        # Ambil Warehouse -> Docking Loc
        warehouse = self.env['stock.warehouse'].search([], limit=1)
        if not warehouse or not warehouse.default_docking_location_id:
             raise UserError(_("Mohon set '3PL Docking Area' di menu Configuration > Warehouses terlebih dahulu."))
        docking_loc = warehouse.default_docking_location_id.id

        self.line_ids.unlink() # Bersihkan line lama

        lines_to_create = []
        for picking in self.picking_ids:
            for move in picking.move_ids:
                quants = self.env['stock.quant'].search([
                    ('location_id', '=', docking_loc),
                    ('product_id', '=', move.product_id.id),
                    ('owner_id', '=', self.renter_id.id),
                    ('quantity', '>', 0)
                ])
                
                total_qty = sum(quants.mapped('quantity'))
                if total_qty > 0:
                    suggested_bin = self._find_best_bin(move.product_id, total_qty)
                    
                    lines_to_create.append({
                        'batch_id': self.id,
                        'product_id': move.product_id.id,
                        'qty_original': total_qty,
                        'qty_to_place': total_qty,
                        'uom_id': move.product_uom.id,
                        'suggested_bin_id': suggested_bin.id if suggested_bin else False,
                        'actual_bin_id': suggested_bin.id if suggested_bin else False,
                    })

        self.write({'line_ids': [(0, 0, val) for val in lines_to_create]})
        self.write({'state': 'process'})

    def _find_best_bin(self, product, qty_needed):
        candidate_bins = self.env['stock.location'].search([
            ('x_is_bin', '=', True),
            ('x_bin_renter_id', '=', self.renter_id.id),
            ('usage', '=', 'internal')
        ])
        for bin_loc in candidate_bins:
            remaining = bin_loc.x_max_capacity - bin_loc.x_current_stock
            if remaining >= qty_needed:
                return bin_loc
        return False

    # --- 2. Action: Submit (Operator) ---
    def action_submit(self):
        """ Operator mengajukan hasil kerja. Tidak ada validasi otomatis. Semua harus approval. """
        self.ensure_one()
        for line in self.line_ids:
            if not line.actual_bin_id:
                raise UserError(_("Mohon isi Actual Bin untuk %s") % line.product_id.display_name)
            
            # Cek Kapasitas (Warning Awal)
            curr = line.actual_bin_id.x_current_stock
            mx = line.actual_bin_id.x_max_capacity
            if mx > 0 and (curr + line.qty_to_place) > mx:
                 raise UserError(_("Bin %s Over Capacity!") % line.actual_bin_id.name)

        self.write({'state': 'approval'})

    # --- 3. Action: Approve (Manager) ---
    def action_approve(self):
        """ Manager menyetujui -> Stok Pindah """
        self.ensure_one()
        
        # Ambil Docking
        warehouse = self.env['stock.warehouse'].search([], limit=1)
        if not warehouse or not warehouse.default_docking_location_id:
             raise UserError(_("Docking Location belum disetting!"))
        docking_loc = warehouse.default_docking_location_id.id
        
        for line in self.line_ids:
            # Create Stock Move
            move_vals = {
                'name': f'Placement: {self.name}',
                'product_id': line.product_id.id,
                'product_uom': line.uom_id.id,
                'product_uom_qty': line.qty_to_place,
                'location_id': docking_loc,
                'location_dest_id': line.actual_bin_id.id,
                'origin': self.name,
                'restrict_partner_id': self.renter_id.id,
                'date': self.date,
            }
            move = self.env['stock.move'].create(move_vals)
            move._action_confirm()
            move._action_assign()
            move.move_line_ids.write({'qty_done': line.qty_to_place})
            move._action_done()

        self.write({'state': 'done'})

    # --- 4. Cancel & Reset Logic ---
    def action_cancel(self):
        """ Bisa cancel selama belum Done """
        for rec in self:
            if rec.state == 'done':
                raise UserError(_("Tidak bisa membatalkan dokumen yang sudah Done (Stok sudah pindah)."))
            rec.state = 'cancel'

    def action_draft(self):
        """ Reset dari Cancel ke Draft """
        self.write({'state': 'draft'})

    # --- Sequence ---
    @api.model
    def create(self, vals):
        if vals.get('name', _('New')) == _('New'):
            vals['name'] = self.env['ir.sequence'].next_by_code('rack.placement.batch') or _('New')
        return super(RackPlacementBatch, self).create(vals)


class RackPlacementLine(models.Model):
    _name = 'rack.placement.line'
    _description = 'Placement Batch Line'

    batch_id = fields.Many2one('rack.placement.batch', string='Batch', ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Product', required=True)
    uom_id = fields.Many2one('uom.uom', string='Unit')
    
    qty_original = fields.Float(string='Orig Qty', readonly=True)
    qty_to_place = fields.Float(string='Qty to Place')
    
    suggested_bin_id = fields.Many2one('stock.location', string='Suggested Bin', readonly=True)
    actual_bin_id = fields.Many2one('stock.location', string='Actual Bin', 
                                    domain="[('x_is_bin','=',True), ('usage','=','internal')]")
    
    reason = fields.Char(string='Deviated Reason')
    is_deviated = fields.Boolean(compute='_compute_deviated')

    @api.depends('suggested_bin_id', 'actual_bin_id')
    def _compute_deviated(self):
        for rec in self:
            rec.is_deviated = (rec.suggested_bin_id != rec.actual_bin_id)

    def action_open_split_wizard(self):
        return {
            'name': _('Split Line'),
            'type': 'ir.actions.act_window',
            'res_model': 'rack.split.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_line_id': self.id,
                'default_current_qty': self.qty_to_place
            }
        }