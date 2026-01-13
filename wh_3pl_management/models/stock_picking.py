from odoo import models, fields, api, _
import logging

_logger = logging.getLogger(__name__)

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    # --- 1. LOGIKA UI (Saat ganti tipe di layar) ---
    @api.onchange('picking_type_id', 'partner_id')
    def _onchange_picking_type_3pl(self):
        # Debug Print: Cek di Log Docker
        print("\n\n=== 3PL ONCHANGE TRIGGERED ===")
        
        if not self.picking_type_id:
            print(">>> No Picking Type Selected")
            return

        print(f">>> Picking Type: {self.picking_type_id.name} (Code: {self.picking_type_id.code})")

        if self.picking_type_id.code == 'incoming':
            warehouse = self.picking_type_id.warehouse_id
            print(f">>> Warehouse: {warehouse.name}")
            print(f">>> Docking Config: Loc={warehouse.default_docking_location_id.name}, Enforce={warehouse.x_enforce_docking_on_receipt}")
            
            # Cek Syarat
            if warehouse.default_docking_location_id and warehouse.x_enforce_docking_on_receipt:
                self.location_dest_id = warehouse.default_docking_location_id.id
                print(f">>> SUCCESS: Destination changed to {self.location_dest_id.name}")
            else:
                print(">>> SKIP: Configuration missing or Enforce unchecked")
        else:
            print(">>> SKIP: Not an incoming picking")
        print("==============================\n")

    # --- 2. LOGIKA BACKEND (Saat tombol Save ditekan) ---
    @api.model
    def create(self, vals):
        # Jalankan create standar dulu
        res = super(StockPicking, self).create(vals)
        
        # Cek ulang setelah jadi record
        if res.picking_type_id.code == 'incoming':
            wh = res.picking_type_id.warehouse_id
            if wh.default_docking_location_id and wh.x_enforce_docking_on_receipt:
                # Paksa update jika belum sesuai
                if res.location_dest_id != wh.default_docking_location_id:
                    res.location_dest_id = wh.default_docking_location_id.id
                    print(f"=== 3PL FORCE UPDATE on SAVE: {res.name} moved to Docking ===")
        
        return res
    
        # --- 3. LOGIKA VALIDASI (Saat tombol Validate ditekan) ---
    def button_validate(self):
        self.ensure_one()
        print(f"\n=== VALIDATING PICKING: {self.name} ===")

        # Logic Cek Owner (Khusus Incoming)
        if self.picking_type_id.code == 'incoming':
            if not self.owner_id:
                print(">>> WARNING: Owner is empty! Launching Wizard...")
                
                return {
                    'name': _('Assign Owner Required'), # Sekarang ini akan berhasil karena _ sudah diimport
                    'type': 'ir.actions.act_window',
                    'res_model': 'stock.owner.wizard',
                    'view_mode': 'form',
                    'target': 'new',
                    'context': {
                        'default_picking_id': self.id,
                        'default_message': 'Barang masuk wajib memiliki Owner. Silakan pilih Owner.'
                    }
                }

        return super(StockPicking, self).button_validate()
