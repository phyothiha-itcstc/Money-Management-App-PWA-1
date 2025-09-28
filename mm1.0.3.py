import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from tkcalendar import DateEntry
import sqlite3, datetime, os

DB_FILE = "expense.db"

def to_myanmar_num(n):
    return str(n).translate(str.maketrans("0123456789","၀၁၂၃၄၅၆၇၈၉"))

# ---------------- Database ----------------
class Database:
    def __init__(self, path=DB_FILE):
        self.conn = sqlite3.connect(path)
        self._create_tables()

    def _create_tables(self):
        cur = self.conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE,
                password TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                date TEXT,
                description TEXT,
                amount REAL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS month_summary (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                year INTEGER,
                month INTEGER,
                total REAL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self.conn.commit()
        cur.execute("SELECT COUNT(*) FROM users")
        if cur.fetchone()[0]==0:
            cur.execute("INSERT INTO users(username,password) VALUES(?,?)", ("admin","1234"))
            self.conn.commit()

    # Login verify
    def verify_user(self, username, password):
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM users WHERE username=? AND password=?", (username,password))
        row = cur.fetchone()
        if row:
            return row[0]
        return None

    # Expense functions
    def add_expense(self, user_id, date_str, desc, amount):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO expenses(user_id,date,description,amount) VALUES(?,?,?,?)",
                    (user_id,date_str,desc,amount))
        self.conn.commit()

    def update_expense(self, exp_id, desc, amount):
        cur = self.conn.cursor()
        cur.execute("UPDATE expenses SET description=?, amount=? WHERE id=?", (desc,amount,exp_id))
        self.conn.commit()

    def delete_expense(self, exp_id):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM expenses WHERE id=?", (exp_id,))
        self.conn.commit()

    def get_expenses(self, user_id):
        cur = self.conn.cursor()
        cur.execute("SELECT id,date,description,amount FROM expenses WHERE user_id=? ORDER BY date ASC", (user_id,))
        return cur.fetchall()

    def get_total(self, user_id):
        cur = self.conn.cursor()
        cur.execute("SELECT SUM(amount) FROM expenses WHERE user_id=?", (user_id,))
        return cur.fetchone()[0] or 0

    # Month-end functions
    def close_month(self, user_id, year:int, month:int):
        cur = self.conn.cursor()
        cur.execute("""
            SELECT SUM(amount) FROM expenses
            WHERE user_id=? AND strftime('%Y', date)=? AND strftime('%m', date)=?
        """, (user_id, str(year), f"{month:02d}"))
        total = cur.fetchone()[0] or 0
        cur.execute("""
            INSERT INTO month_summary(user_id,year,month,total) VALUES(?,?,?,?)
        """,(user_id,year,month,total))
        self.conn.commit()
        return total

    def start_new_month(self, user_id, year:int, month:int):
        # Here you could add placeholders or carryover if needed
        pass

    def get_month_summary(self, user_id):
        cur = self.conn.cursor()
        cur.execute("SELECT year,month,total,created_at FROM month_summary WHERE user_id=? ORDER BY year,month", (user_id,))
        return cur.fetchall()

# ---------------- App ----------------
class ExpenseApp:
    def __init__(self, root, db, user_id):
        self.root = root
        self.db = db
        self.user_id = user_id
        self.root.title("ငွေအသုံးစာရင်းမှတ်တမ်း")
        self.root.geometry("950x600")

        self.new_month = False  # Flag for new month

        self._build_ui()
        self.refresh()

    def _build_ui(self):
        top_frame = tk.Frame(self.root)
        top_frame.pack(pady=5)

        # Date and time entry
        tk.Label(top_frame, text="နေ့စွဲ").grid(row=0,column=0,padx=5)
        self.date_entry = DateEntry(top_frame,width=12,background="darkblue",foreground="white",borderwidth=2)
        self.date_entry.set_date(datetime.date.today())
        self.date_entry.grid(row=0,column=1,padx=5)

        tk.Label(top_frame,text="အချိန်").grid(row=0,column=2,padx=5)
        self.time_entry = ttk.Combobox(top_frame,width=6,
                        values=[f"{h:02d}:{m:02d}" for h in range(24) for m in (0,30)])
        self.time_entry.set(datetime.datetime.now().strftime("%H:%M"))
        self.time_entry.grid(row=0,column=3,padx=5)

        tk.Label(top_frame,text="အသုံးအကြောင်းအရာ").grid(row=0,column=4,padx=5)
        self.desc_entry = tk.Entry(top_frame,width=20)
        self.desc_entry.grid(row=0,column=5,padx=5)

        tk.Label(top_frame,text="ပမာဏ").grid(row=0,column=6,padx=5)
        self.amount_entry = tk.Entry(top_frame,width=10)
        self.amount_entry.grid(row=0,column=7,padx=5)

        tk.Button(top_frame,text="အသစ်ထည့်မယ်",command=self.new_entry).grid(row=0,column=8,padx=5)
        tk.Button(top_frame,text="ဖျက်မယ်",command=self.delete_entry).grid(row=0,column=9,padx=5)
        tk.Button(top_frame,text="လချုပ်",command=self.close_month_ui).grid(row=0,column=10,padx=5)
        tk.Button(top_frame,text="လစာရင်းကြည့်မယ်",command=self.show_month_records_ui).grid(row=0,column=11,padx=5)

        # Treeview
        self.tree = ttk.Treeview(self.root, columns=("id","date","desc","amount"), show="headings")
        self.tree.heading("date",text="နေ့စွဲ/အချိန်")
        self.tree.heading("desc",text="အသုံးအကြောင်းအရာ")
        self.tree.heading("amount",text="ပမာဏ")
        self.tree.column("id", width=0, stretch=False)
        self.tree.pack(fill=tk.BOTH, expand=True,pady=5)
        self.tree.bind("<Double-1>",self.on_double_click)

        self.total_var = tk.StringVar()
        tk.Label(self.root,textvariable=self.total_var,font=("Arial",14)).pack(pady=2)

        self.notice_var = tk.StringVar()
        tk.Label(self.root,textvariable=self.notice_var,fg="blue",font=("Arial",11,"italic")).pack(pady=2)

    # ---------------- Entry Functions ----------------
    def new_entry(self):
        dt_str = f"{self.date_entry.get_date().strftime('%Y-%m-%d')} {self.time_entry.get()}"
        desc = self.desc_entry.get()
        amount = self.amount_entry.get()
        try:
            amt = float(amount)
            self.db.add_expense(self.user_id, dt_str, desc, amt)
            self.refresh()
            self.desc_entry.delete(0,tk.END)
            self.amount_entry.delete(0,tk.END)
            self.notice_var.set(f"{to_myanmar_num(int(amt))} ကျပ် အသစ်ထည့်ပြီးပါပြီ ✔")
        except ValueError:
            messagebox.showerror("အမှား","ပမာဏမှန်မှန်ရေးပါ")

    def on_double_click(self,event):
        selected = self.tree.selection()
        if not selected: return
        item = self.tree.item(selected)
        exp_id, date, desc, amount = item["values"]
        if exp_id=="": return
        try:
            amount_en = int(str(amount).translate(str.maketrans("၀၁၂၃၄၅၆၇၈၉","0123456789")))
        except:
            amount_en = amount
        new_desc = simpledialog.askstring("ပြင်မယ်","အသုံးအကြောင်းအရာ:",initialvalue=desc)
        new_amount = simpledialog.askstring("ပြင်မယ်","ပမာဏ:",initialvalue=amount_en)
        if new_desc and new_amount:
            try:
                amt = float(new_amount)
                self.db.update_expense(exp_id,new_desc,amt)
                self.refresh()
                self.notice_var.set(f"{to_myanmar_num(int(amt))} ကျပ် ပြင်ပြီးပါပြီ ✔")
            except ValueError:
                messagebox.showerror("အမှား","ပမာဏမှန်မှန်ရေးပါ")

    def delete_entry(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("အမှား","ဖျက်လိုသည့် row ရွေးပါ")
            return
        item = self.tree.item(selected)
        exp_id = item["values"][0]
        if exp_id=="": 
            messagebox.showwarning("အမှား","စုစုပေါင်း / separator row ကို ဖျက်၍ မရပါ")
            return
        if messagebox.askyesno("ဖျက်မည်","အမှန်ပေါက် ဖျက်မည်လား?"):
            self.db.delete_expense(exp_id)
            self.refresh()
            self.notice_var.set("Row ဖျက်ပြီးပါပြီ ✔")

    def delete_entry(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("အမှား","ဖျက်လိုသည့် row ရွေးပါ")
            return
        item = self.tree.item(selected)
        exp_id = item["values"][0]
        if exp_id=="": 
            messagebox.showwarning("အမှား","စုစုပေါင်း / separator row ကို ဖျက်၍ မရပါ")
            return
        if messagebox.askyesno("ဖျက်မည်","အမှန်ပေါက် ဖျက်မည်လား?"):
            self.db.delete_expense(exp_id)
            self.refresh()
            self.notice_var.set("Row ဖျက်ပြီးပါပြီ ✔")

    def refresh(self, month=None, year=None):
        self.tree.delete(*self.tree.get_children())
        expenses = self.db.get_expenses(self.user_id)
        prev_date = None
        daily_total = 0
        for exp_id, date_str, desc, amount in expenses:
            dt_obj = datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
            if month and year:
                if dt_obj.month != month or dt_obj.year != year:
                    continue
            dt_disp = dt_obj.strftime("%d/%m/%y %H:%M")
            amt_myan = to_myanmar_num(int(amount))
            if prev_date and prev_date != dt_obj.date():
                self.tree.insert("",tk.END,values=("",f"စုစုပေါင်း {to_myanmar_num(daily_total)} ကျပ်","",""))
                self.tree.insert("",tk.END,values=("", "--------","--------",""))
                daily_total=0
            self.tree.insert("",tk.END,values=(exp_id,dt_disp,desc,amt_myan))
            daily_total+=int(amount)
            prev_date = dt_obj.date()
        if prev_date:
            self.tree.insert("",tk.END,values=("",f"စုစုပေါင်း {to_myanmar_num(daily_total)} ကျပ်","",""))
        total_all = self.db.get_total(self.user_id)
        self.total_var.set(f"စုစုပေါင်း: {to_myanmar_num(int(total_all))} ကျပ်")

    # ---------------- Month-end ----------------
    def close_month_ui(self):
        today = datetime.date.today()
        total = self.db.close_month(self.user_id, today.year, today.month)
        messagebox.showinfo("လချုပ်ပြီးပါပြီ", f"{today.month}/{today.year} လ စုစုပေါင်း: {to_myanmar_num(int(total))} ကျပ်")
        next_month = today.month+1 if today.month<12 else 1
        next_year = today.year if today.month<12 else today.year+1
        self.db.start_new_month(self.user_id,next_year,next_month)
        self.new_month = True
        self.date_entry.set_date(datetime.date(next_year,next_month,1))
        self.refresh()

    # ---------------- Show Month Records ----------------
    def show_month_records_ui(self):
        summary = self.db.get_month_summary(self.user_id)
        # Dropdown for month/year
        win = tk.Toplevel(self.root)
        win.title("လစာရင်းရွေးချယ်")
        tk.Label(win,text="Year").grid(row=0,column=0,padx=5,pady=5)
        years = sorted(list(set([y for y,m,total,dt in summary])))
        year_cb = ttk.Combobox(win,values=years)
        year_cb.grid(row=0,column=1,padx=5,pady=5)
        tk.Label(win,text="Month").grid(row=0,column=2,padx=5,pady=5)
        months = sorted(list(set([m for y,m,total,dt in summary])))
        month_cb = ttk.Combobox(win,values=months)
        month_cb.grid(row=0,column=3,padx=5,pady=5)
        def show_records():
            y = int(year_cb.get())
            m = int(month_cb.get())
            self.refresh(month=m,year=y)
            win.destroy()
        tk.Button(win,text="Show",command=show_records).grid(row=0,column=4,padx=5,pady=5)

    # ---------------- Export ----------------
    def export_records(self):
        filename = filedialog.asksaveasfilename(defaultextension=".txt",
                                                filetypes=[("Text Files","*.txt")])
        if not filename: return
        expenses = self.db.get_expenses(self.user_id)
        with open(filename,"w",encoding="utf-8") as f:
            for exp_id, date_str, desc, amount in expenses:
                f.write(f"{date_str}\t{desc}\t{amount}\n")
        messagebox.showinfo("Export",f"Exported to {filename} successfully!")

# ---------------- Login ----------------
class LoginWindow:
    def __init__(self, root, db):
        self.root = root
        self.db = db
        self.root.title("Login")
        self.root.geometry("300x150")
        tk.Label(root,text="Username").pack(pady=5)
        self.user_ent = tk.Entry(root)
        self.user_ent.pack(pady=5)
        tk.Label(root,text="Password").pack(pady=5)
        self.pass_ent = tk.Entry(root,show="*")
        self.pass_ent.pack(pady=5)
        self.show_var = tk.BooleanVar()
        tk.Checkbutton(root,text="Show Password",variable=self.show_var,command=self.toggle_password).pack()
        tk.Button(root,text="Login",command=self.try_login).pack(pady=10)

    def toggle_password(self):
        self.pass_ent.config(show="" if self.show_var.get() else "*")

    def try_login(self):
        u = self.user_ent.get()
        p = self.pass_ent.get()
        user_id = self.db.verify_user(u,p)
        if user_id:
            self.root.destroy()
            main = tk.Tk()
            ExpenseApp(main,self.db,user_id)
            main.mainloop()
        else:
            messagebox.showerror("အမှား","Username / Password မှားနေပါတယ်")

# ---------------- Main ----------------
if __name__=="__main__":
    db = Database()
    root = tk.Tk()
    LoginWindow(root, db)
    root.mainloop()
