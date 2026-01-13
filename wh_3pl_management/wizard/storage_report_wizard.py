from odoo import models, fields, api

class StorageReportWizard(models.TransientModel):
    _name = 'storage.report.wizard'
    _description = 'Storage Availability Report Wizard'

    renter_id = fields.Many2one('res.partner', string='Renter / Owner', 
                                help="Kosongkan untuk menampilkan semua Renter")

    def action_print_html_report(self):
        """ Panggil Report Action dengan data dari Wizard """
        data = {
            'renter_id': self.renter_id.id,
            'renter_name': self.renter_id.name or 'All Renters'
        }
        return self.env.ref('wh_3pl_management.action_report_storage_availability_html').report_action(self, data=data)