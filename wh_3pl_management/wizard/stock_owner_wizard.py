from odoo import models, fields, api

class StockOwnerWizard(models.TransientModel):
    _name = 'stock.owner.wizard'
    _description = 'Wizard to Force Assign Owner'

    picking_id = fields.Many2one('stock.picking', string="Picking", required=True, readonly=True)
    message = fields.Text(string="Message", readonly=True)
    owner_id = fields.Many2one('res.partner', string="Select Owner", required=True)

    def action_assign_and_validate(self):
        self.ensure_one()
        
        # 1. Update Owner di Picking
        self.picking_id.write({
            'owner_id': self.owner_id.id
        })
        print(f">>> WIZARD: Owner assigned to {self.owner_id.name}")

        # 2. Panggil ulang validate picking
        return self.picking_id.button_validate()