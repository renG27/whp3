from odoo import http
from odoo.http import request
import werkzeug.utils

class StorageDashboardController(http.Controller):
    
    @http.route('/3pl/check_history/<int:quant_id>', type='http', auth='user')
    def check_history_by_quant(self, quant_id, **kwargs):
        # 1. Cari ID Server Action yang kita buat di XML
        action_xmlid = 'wh_3pl_management.action_open_quant_history_dynamic'
        action_record = request.env.ref(action_xmlid, raise_if_not_found=False)
        
        if not action_record:
            return "Error: Server Action not found. Please upgrade module."

        # 2. Redirect ke Server Action
        # Parameter active_id=quant_id akan dibaca oleh Python code di Server Action
        redirect_url = f"/web#action={action_record.id}&active_id={quant_id}"
        
        return werkzeug.utils.redirect(redirect_url)