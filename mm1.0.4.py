# import statements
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
        # Default admin
        cur.execute("SELECT COUNT(*) FROM users")
        if cur.fetchone()[0]==0:
            cur.execute("INSERT INTO users(username,password) VALUES(?,?)", ("admin","1234"))
            self.conn.commit()

    # ---------------- User ----------------
    def verify_user(self, username, password):
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM users WHERE username=? AND password=?", (username,password))
        row = cur.fetchone()
        return row[0] if row else None

    # ---------------- Expenses ----------------
    def add_expense(self,user_id,date_str,desc,amount):
        cur=self.conn.cursor()
        cur.execute("INSERT INTO expenses(user_id,date,description,amount) VALUES(?,?,?,?)",
                    (user_id,date_str,desc,amount))
        self.conn.commit()

    def update_expense(self,exp_id,desc,amount):
        cur=self.conn.cursor()
        cur.execute("UPDATE expenses SET description=?,amount=? WHERE id=?",(desc,amount,exp_id))
        self.conn.commit()

    def delete_expense(self,exp_id):
        cur=self.conn.cursor()
        cur.execute("DELETE FROM expenses WHERE id=?",(exp_id,))
        self.conn.commit()

    def get_expenses(self,user_id,month=None,year=None):
        cur=self.conn.cursor()
        if month and year:
            cur.execute("SELECT id,date,description,amount FROM expenses WHERE user_id=? AND strftime('%Y',date)=? AND strftime('%m',date)=? ORDER BY date ASC",
                        (user_id,str(year),f"{month:02d}"))
        else:
            cur.execute("SELECT id,date,description,amount FROM expenses WHERE user_id=? ORDER BY date ASC",(user_id,))
        return cur.fetchall()

    def get_total(self,user_id,month=None,year=None):
        cur=self.conn.cursor()
        if month and year:
            cur.execute("SELECT SUM(amount) FROM expenses WHERE user_id=? AND strftime('%Y',date)=? AND strftime('%m',date)=?",
                        (user_id,str(year),f"{month:02d}"))
        else:
            cur.execute("SELECT SUM(amount) FROM expenses WHERE user_id=?",(user_id,))
        return cur.fetchone()[0] or 0

    # ---------------- Month-end ----------------
    def close_month(self,user_id,year,month):
        total = self.get_total(user_id,month,year)
        cur = self.conn.cursor()
        cur.execute("INSERT INTO month_summary(user_id,year,month,total) VALUES(?,?,?,?)",(user_id,year,month,total))
        self.conn.commit()
        # Delete all expenses for next month start fresh
        cur.execute("DELETE FROM expenses WHERE user_id=? AND strftime('%Y',date)=? AND strftime('%m',date)=?",
                    (user_id,str(year),f"{month:02d}"))
        self.conn.commit()
        return total

    def get_month_summary(self,user_id):
        cur=self.conn.cursor()
        cur.execute("SELECT year,month,total,created_at FROM month_summary WHERE user_id=? ORDER BY year,month",(user_id,))
        return cur.fetchall()

# ---------------- App ----------------
class ExpenseApp:
    def __init__(self, root, db, user_id):
        self.root=root
        self.db=db
        self.user_id=user_id
        self.root.title("ငွေအသုံးစာရင်း")
        self.root.geometry("950x600")
        self.build_ui()
        self.refresh()

    def build_ui(self):
        # Top frame: entry
        top=tk.Frame(self.root); top.pack(pady=5)
        tk.Label(top,text="နေ့စွဲ").grid(row=0,column=0)
        self.date_entry = DateEntry(top,width=12); self.date_entry.set_date(datetime.date.today()); self.date_entry.grid(row=0,column=1)
        tk.Label(top,text="အချိန်").grid(row=0,column=2)
        self.time_entry = ttk.Combobox(top,width=6,values=[f"{h:02d}:{m:02d}" for h in range(24) for m in (0,30)])
        self.time_entry.set(datetime.datetime.now().strftime("%H:%M")); self.time_entry.grid(row=0,column=3)
        tk.Label(top,text="အသုံးအကြောင်းအရာ").grid(row=0,column=4)
        self.desc_entry=tk.Entry(top,width=20); self.desc_entry.grid(row=0,column=5)
        tk.Label(top,text="ပမာဏ").grid(row=0,column=6)
        self.amount_entry=tk.Entry(top,width=10); self.amount_entry.grid(row=0,column=7)
        tk.Button(top,text="အသစ်ထည့်",command=self.new_entry).grid(row=0,column=8)
        tk.Button(top,text="ဖျက်",command=self.delete_entry).grid(row=0,column=9)
        tk.Button(top,text="လချုပ်",command=self.close_month_ui).grid(row=0,column=10)
        tk.Button(top,text="လစာရင်း",command=self.show_month_summary_ui).grid(row=0,column=11)
        tk.Button(top,text="Export",command=self.export_records).grid(row=0,column=12)

        # Treeview
        self.tree = ttk.Treeview(self.root,columns=("id","date","desc","amount"),show="headings")
        self.tree.heading("date",text="နေ့စွဲ/အချိန်"); self.tree.heading("desc",text="အသုံးအကြောင်းအရာ")
        self.tree.heading("amount",text="ပမာဏ"); self.tree.column("id",width=0,stretch=False)
        self.tree.pack(fill=tk.BOTH,expand=True,pady=5)
        self.tree.bind("<Double-1>",self.edit_entry)
        self.total_var = tk.StringVar(); tk.Label(self.root,textvariable=self.total_var,font=("Arial",14)).pack()
        self.notice_var = tk.StringVar(); tk.Label(self.root,textvariable=self.notice_var,fg="blue",font=("Arial",11,"italic")).pack()

    # ---------------- Entry Functions ----------------
    def new_entry(self):
        dt_str = f"{self.date_entry.get_date().strftime('%Y-%m-%d')} {self.time_entry.get()}"
        desc = self.desc_entry.get(); amt_str=self.amount_entry.get()
        try:
            amt=float(amt_str)
            self.db.add_expense(self.user_id,dt_str,desc,amt)
            self.refresh()
            self.desc_entry.delete(0,tk.END); self.amount_entry.delete(0,tk.END)
            self.notice_var.set(f"{to_myanmar_num(int(amt))} ကျပ် ထည့်ပြီး ✔")
        except: messagebox.showerror("Error","ပမာဏမှန်မှန်ရေးပါ")

    def edit_entry(self,event):
        sel=self.tree.selection(); 
        if not sel: return
        item=self.tree.item(sel)
        exp_id,date,desc,amount=item["values"]
        if exp_id=="": return
        try: amount_en=int(str(amount).translate(str.maketrans("၀၁၂၃၄၅၆၇၈၉","0123456789")))
        except: amount_en=amount
        new_desc=simpledialog.askstring("ပြင်မယ်","အသုံးအကြောင်းအရာ",initialvalue=desc)
        new_amt=simpledialog.askstring("ပြင်မယ်","ပမာဏ",initialvalue=amount_en)
        if new_desc and new_amt:
            try:
                amt=float(new_amt)
                self.db.update_expense(exp_id,new_desc,amt)
                self.refresh(); self.notice_var.set(f"{to_myanmar_num(int(amt))} ကျပ် ပြင်ပြီး ✔")
            except: messagebox.showerror("Error","ပမာဏမှန်မှန်ရေးပါ")

    def delete_entry(self):
        sel=self.tree.selection(); 
        if not sel: messagebox.showwarning("Error","Row ရွေးပါ"); return
        item=self.tree.item(sel)
        exp_id=item["values"][0]; 
        if exp_id=="": messagebox.showwarning("Error","Summary row ဖျက်၍မရ"); return
        if messagebox.askyesno("Confirm","ဖျက်မယ်လား?"): self.db.delete_expense(exp_id); self.refresh(); self.notice_var.set("Row ဖျက်ပြီး ✔")

    def refresh(self,month=None,year=None):
        self.tree.delete(*self.tree.get_children())
        expenses=self.db.get_expenses(self.user_id,month,year)
        prev_date=None; daily_total=0
        for exp_id,date_str,desc,amount in expenses:
            dt_obj=datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
            dt_disp=dt_obj.strftime("%d/%m/%y %H:%M")
            amt_myan=to_myanmar_num(int(amount))
            if prev_date and prev_date!=dt_obj.date():
                self.tree.insert("",tk.END,values=("",f"စုစုပေါင်း {to_myanmar_num(daily_total)} ကျပ်","",""))
                self.tree.insert("",tk.END,values=("", "--------","--------",""))
                daily_total=0
            self.tree.insert("",tk.END,values=(exp_id,dt_disp,desc,amt_myan))
            daily_total+=int(amount); prev_date=dt_obj.date()
        if prev_date: self.tree.insert("",tk.END,values=("",f"စုစုပေါင်း {to_myanmar_num(daily_total)} ကျပ်","",""))
        total_all=self.db.get_total(self.user_id,month,year)
        self.total_var.set(f"စုစုပေါင်း: {to_myanmar_num(int(total_all))} ကျပ်")

    # ---------------- Month-end ----------------
    def close_month_ui(self):
        today=datetime.date.today()
        total=self.db.close_month(self.user_id,today.year,today.month)
        messagebox.showinfo("လချုပ်ပြီး ✔",f"{today.month}/{today.year} လ စုစုပေါင်း {to_myanmar_num(int(total))} ကျပ်")
        # next month start
        next_month = today.month+1 if today.month<12 else 1
        next_year = today.year if today.month<12 else today.year+1
        self.date_entry.set_date(datetime.date(next_year,next_month,1))
        self.refresh()

    # ---------------- Month summary tab ----------------
    def show_month_summary_ui(self):
        win=tk.Toplevel(self.root); win.title("လအလိုက် စုစုပေါင်း")
        summary=self.db.get_month_summary(self.user_id)
        tree=ttk.Treeview(win,columns=("year","month","total"),show="headings")
        tree.heading("year",text="Year"); tree.heading("month",text="Month"); tree.heading("total",text="စုစုပေါင်း")
        tree.pack(fill=tk.BOTH,expand=True)
        total_all=0
        for y,m,total,dt in summary:
            tree.insert("",tk.END,values=(y,m,to_myanmar_num(int(total))))
            total_all+=total
        tk.Label(win,text=f"စုစုပေါင်း: {to_myanmar_num(int(total_all))} ကျပ်",font=("Arial",12,"bold")).pack(pady=5)

    # ---------------- Export ----------------
    def export_records(self):
        path=filedialog.asksaveasfilename(defaultextension=".txt")
        if not path: return
        with open(path,"w",encoding="utf-8") as f:
            for child in self.tree.get_children():
                f.write(str(self.tree.item(child)["values"])+"\n")
            f.write(f"\n{self.total_var.get()}\n")
        messagebox.showinfo("Export ✔","Exported successfully!")

# ---------------- Login ----------------
class LoginWindow:
    def __init__(self, root, db):
        self.root=root; self.db=db; self.root.title("Login"); self.root.geometry("300x150")
        tk.Label(root,text="Username").pack(pady=5)
        self.user_ent=tk.Entry(root); self.user_ent.pack(pady=5)
        tk.Label(root,text="Password").pack(pady=5)
        self.pass_ent=tk.Entry(root,show="*"); self.pass_ent.pack(pady=5)
        self.show_var=tk.BooleanVar()
        tk.Checkbutton(root,text="Show",variable=self.show_var,command=self.toggle_password).pack()
        tk.Button(root,text="Login",command=self.try_login).pack(pady=10)

    def toggle_password(self):
        self.pass_ent.config(show="" if self.show_var.get() else "*")

    def try_login(self):
        u=self.user_ent.get(); p=self.pass_ent.get()
        user_id=self.db.verify_user(u,p)
        if user_id: self.root.destroy(); main=tk.Tk(); ExpenseApp(main,self.db,user_id); main.mainloop()
        else: messagebox.showerror("Error","Username / Password မှားနေပါသည်")

# ---------------- Main ----------------
if __name__=="__main__":
    db=Database()
    root=tk.Tk()
    LoginWindow(root,db)
    root.mainloop()
