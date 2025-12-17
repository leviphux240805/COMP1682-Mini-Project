import os
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

class SupabaseManager:
    def __init__(self):
        self.url = os.getenv("SUPABASE_URL")
        self.key = os.getenv("SUPABASE_KEY")
        self.client: Client = None
        
        if self.url and self.key:
            try:
                self.client = create_client(self.url, self.key)
                print("✅ Connected to Supabase")
            except Exception as e:
                print(f"❌ Failed to connect to Supabase: {e}")
        else:
            print("⚠️ SUPABASE_URL or SUPABASE_KEY not set.")

    def get_employee_budget(self, full_name):
        """
        Retrieves comprehensive budget report for a specific employee,
        calculating remaining balances against policies.
        """
        if not self.client:
            return "Error: Database connection not established."

        try:
            # 1. Get Employee ID
            res = self.client.table('employees').select('id, full_name, email, department').eq('full_name', full_name).execute()
            
            if not res.data:
                return f"No employee found with name: {full_name}"
            
            employee = res.data[0]
            employee_id = employee['id']
            
            # 2. Get All Policies (to map limits)
            policies_res = self.client.table('expense_policies').select('*').execute()
            policies = {p['id']: p for p in policies_res.data}
            
            # 3. Get Expense Claims
            claims_res = self.client.table('expense_claims').select('*').eq('employee_id', employee_id).execute()
            
            # 4. Aggregation Logic
            category_spending = {} # policy_id -> total_spent
            recent_claims = []
            
            for claim in claims_res.data:
                if claim['status'] == 'rejected':
                    continue
                    
                pid = claim['policy_id']
                amount = float(claim['amount_claimed'])
                
                # Identify Policy Name
                policy_name = "Uncategorized"
                if pid and pid in policies:
                    policy_name = policies[pid]['item_name']
                    
                recent_claims.append(f"- {claim['date'] if 'date' in claim else 'Recent'}: ${amount} for {policy_name} ({claim['description']})")
                
                # Aggregate
                if pid:
                    category_spending[pid] = category_spending.get(pid, 0) + amount

            # 5. Generate Report
            report_lines = [f"**Budget Report for {employee['full_name']}**"]
            report_lines.append(f"**Department:** {employee['department']}")
            report_lines.append("\n**Category Breakdown (Calculated):**")
            
            total_spent_all = 0
            
            for pid, policy in policies.items():
                spent = category_spending.get(pid, 0)
                limit = float(policy['limit_amount']) if policy['limit_amount'] else 0
                frequency = policy['frequency']
                item = policy['item_name']
                
                # Only show if there is activity or it's a major category
                # For this request, let's show everything so the user sees "Remaining"
                
                remaining_str = "N/A"
                if limit > 0:
                     remaining = limit - spent
                     remaining_str = f"${remaining:.2f}"
                
                # Add to report if relevant (spent > 0 or it's a common query)
                # To be safe, we list matches.
                if spent > 0 or "Office" in item or "Internet" in item:
                    report_lines.append(f"- **{item}** ({frequency}): Spent ${spent:.2f} / Limit ${limit:.2f} -> **Remaining: {remaining_str}**")
                
                total_spent_all += spent

            report_lines.append(f"\n**Total Spent (All Categories):** ${total_spent_all:.2f}")
            report_lines.append("\n**Recent Transactions:**")
            report_lines.extend(recent_claims[-5:] if recent_claims else ["None"]) # Show last 5
            
            return "\n".join(report_lines)

        except Exception as e:
            return f"Error calculating budget: {e}"

    def list_employees(self):
        """
        Returns a list of all employee full names.
        """
        if not self.client:
            return []
        
        # Return cached if available to save DB calls
        if hasattr(self, '_employee_cache') and self._employee_cache:
            return self._employee_cache

        try:
            res = self.client.table('employees').select('full_name').execute()
            self._employee_cache = [e['full_name'] for e in res.data]
            return self._employee_cache
        except Exception as e:
            print(f"Error listing employees: {e}")
            return []
