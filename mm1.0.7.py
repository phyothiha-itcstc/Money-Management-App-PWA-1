import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from tkcalendar import DateEntry
import sqlite3, datetime, os

DB_FILE = "expense.db"

# ---------- Helpers ----------
def to_myanmar_num(n):
    return str(n).translate(str.maketrans("0123456789","၀၁၂၃၄၅၆၇၈၉"))

def format_amount(n):
    """Format number with thousand separator"""
    try:
        n_int = int(str(n).translate(str.maketrans("၀၁၂၃၄၅၆၇၈၉","0123456789")))
    except:
        n_int = int(n)
    return f"{n_int:,}"

# ---------- Database ----------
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

    def verify_user(self, username, password):
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM users WHERE username=? AND password=?", (username,password))
        row = cur.fetchone()
        return row[0] if row else None

    def add_expense(self,user_id,date_str,desc,amt):
        cur=self.conn.cursor()
        cur.execute("INSERT INTO expenses(user_id,date,description,amount) VALUES(?,?,?,?)",
                    (user_id,date_str,desc,amt))
        self.conn.commit()

    def update_expense(self,exp_id,desc,amt):
        cur=self.conn.cursor()
        cur.execute("UPDATE expenses SET description=?, amount=? WHERE id=?", (desc,amt,exp_id))
        self.conn.commit()

    def delete_expense(self,exp_id):
        cur=self.conn.cursor()
        cur.execute("DELETE FROM expenses WHERE id=?", (exp_id,))
        self.conn.commit()

    def get_expenses(self,user_id,year=None,month=None):
        cur=self.conn.cursor()
        if year and month:
            cur.execute("SELECT id,date,description,amount FROM expenses WHERE user_id=? AND strftime('%Y',date)=? AND strftime('%m',date)=? ORDER BY date ASC",
                        (user_id,str(year),f"{month:02d}"))
        else:
            cur.execute("SELECT id,date,description,amount FROM expenses WHERE user_id=? ORDER BY date ASC",(user_id,))
        return cur.fetchall()

    def get_total(self,user_id,year=None,month=None):
        cur=self.conn.cursor()
        if year and month:
            cur.execute("SELECT SUM(amount) FROM expenses WHERE user_id=? AND strftime('%Y',date)=? AND strftime('%m',date)=?",
                        (user_id,str(year),f"{month:02d}"))
        else:
            cur.execute("SELECT SUM(amount) FROM expenses WHERE user_id=?",(user_id,))
        return cur.fetchone()[0] or 0

    def close_month(self,user_id,year,month):
        total=self.get_total(user_id,year,month)
        cur=self.conn.cursor()
        cur.execute("INSERT INTO month_summary(user_id,year,month,total) VALUES(?,?,?,?)",(user_id,year,month,total))
        self.conn.commit()
        return total

    def get_month_summaries(self,user_id):
        cur=self.conn.cursor()
        cur.execute("SELECT id,year,month,total FROM month_summary WHERE user_id=? ORDER BY year DESC, month DESC",(user_id,))
        return cur.fetchall()

# ---------- App ----------
class ExpenseApp:
    def __init__(self,root,db,user_id):
        self.root=root
        self.db=db
        self.user_id=user_id
        self.root.title("💰 ငွေအသုံးစာရင်းမှတ်တမ်း")
        self.root.geometry("1000x600")
        self.root.configure(bg="#f5f5f5")

        self.build_ui()
        self.refresh_daily()
        self.refresh_summary()

    def build_ui(self):
        # Notebook tabs
        self.notebook = ttk.Notebook(self.root)
        self.daily_tab = tk.Frame(self.notebook, bg="#f5f5f5")
        self.summary_tab = tk.Frame(self.notebook, bg="#f5f5f5")
        self.notebook.add(self.daily_tab,text="နေ့စဉ်အသုံး")
        self.notebook.add(self.summary_tab,text="လအလိုက်ကြည့်ရှုရန်")
        self.notebook.pack(fill=tk.BOTH,expand=True)

        # --- Daily Tab UI ---
        top_frame = tk.Frame(self.daily_tab,bg="#f5f5f5",pady=10)
        top_frame.pack(fill=tk.X,padx=10)
        tk.Label(top_frame,text="နေ့စွဲ",bg="#f5f5f5",font=("Helvetica",10,"bold")).grid(row=0,column=0,padx=5)
        self.date_entry = DateEntry(top_frame,width=12,background="darkblue",foreground="white",borderwidth=2)
        self.date_entry.set_date(datetime.date.today())
        self.date_entry.grid(row=0,column=1,padx=5)
        tk.Label(top_frame,text="အချိန်",bg="#f5f5f5",font=("Helvetica",10,"bold")).grid(row=0,column=2,padx=5)
        self.time_entry = ttk.Combobox(top_frame,width=6,values=[f"{h:02d}:{m:02d}" for h in range(24) for m in (0,30)])
        self.time_entry.set(datetime.datetime.now().strftime("%H:%M"))
        self.time_entry.grid(row=0,column=3,padx=5)
        tk.Label(top_frame,text="အသုံးအကြောင်းအရာ",bg="#f5f5f5",font=("Helvetica",10,"bold")).grid(row=0,column=4,padx=5)
        self.desc_entry = tk.Entry(top_frame,width=20)
        self.desc_entry.grid(row=0,column=5,padx=5)
        tk.Label(top_frame,text="ပမာဏ",bg="#f5f5f5",font=("Helvetica",10,"bold")).grid(row=0,column=6,padx=5)
        self.amount_entry = tk.Entry(top_frame,width=10)
        self.amount_entry.grid(row=0,column=7,padx=5)
        tk.Button(top_frame,text="အသစ်ထည့်မယ်",bg="#4CAF50",fg="white",font=("Helvetica",10,"bold"),command=self.new_entry).grid(row=0,column=8,padx=5)
        tk.Button(top_frame,text="ဖျက်မယ်",bg="#F44336",fg="white",font=("Helvetica",10,"bold"),command=self.delete_entry).grid(row=0,column=9,padx=5)
        tk.Button(top_frame,text="လချုပ်",bg="#2196F3",fg="white",font=("Helvetica",10,"bold"),command=self.close_month_ui).grid(row=0,column=10,padx=5)

        # Treeview for daily
        columns = ("id","date","desc","amount")
        self.tree = ttk.Treeview(self.daily_tab,columns=columns,show="headings")
        self.tree.heading("date",text="နေ့စွဲ/အချိန်")
        self.tree.heading("desc",text="အသုံးအကြောင်းအရာ")
        self.tree.heading("amount",text="ပမာဏ",anchor="e")
        self.tree.column("id",width=0,stretch=False)
        self.tree.column("amount",width=120,anchor="e")
        self.tree.pack(fill=tk.BOTH,expand=True,padx=10,pady=5)
        self.tree.bind("<Double-1>",self.edit_entry)

        self.total_var=tk.StringVar()
        tk.Label(self.daily_tab,textvariable=self.total_var,font=("Helvetica",12,"bold"),bg="#f5f5f5").pack(pady=2)
        self.notice_var=tk.StringVar()
        tk.Label(self.daily_tab,textvariable=self.notice_var,font=("Helvetica",10,"italic"),bg="#f5f5f5",fg="blue").pack()

        # --- Summary Tab UI ---
        sum_frame = tk.Frame(self.summary_tab,bg="#f5f5f5")
        sum_frame.pack(fill=tk.X,pady=5)
        self.summary_tree = ttk.Treeview(self.summary_tab,columns=("id","month","total"),show="headings")
        self.summary_tree.heading("month",text="လ/နှစ်")
        self.summary_tree.heading("total",text="စုစုပေါင်း",anchor="e")
        self.summary_tree.column("id",width=0,stretch=False)
        self.summary_tree.column("total",width=150,anchor="e")
        self.summary_tree.pack(fill=tk.BOTH,expand=True,padx=10,pady=5)
        self.summary_tree.bind("<Double-1>",self.show_month_details)
        self.export_btn = tk.Button(self.summary_tab,text="Export Selected Month",command=self.export_selected_month,bg="#FF9800",fg="white",font=("Helvetica",10,"bold"))
        self.export_btn.pack(pady=5)

    # ---------- Daily Functions ----------
    def new_entry(self):
        dt_str=f"{self.date_entry.get_date().strftime('%Y-%m-%d')} {self.time_entry.get()}"
        desc=self.desc_entry.get()
        amount=self.amount_entry.get()
        try:
            amt=float(amount)
            self.db.add_expense(self.user_id,dt_str,desc,amt)
            self.refresh_daily()
            self.desc_entry.delete(0,tk.END)
            self.amount_entry.delete(0,tk.END)
            self.notice_var.set(f"{to_myanmar_num(int(amt))} ကျပ် အသစ်ထည့်ပြီး ✔")
        except:
            messagebox.showerror("အမှား","ပမာဏမှန်မှန်ရေးပါ")

    def edit_entry(self,event):
        selected=self.tree.selection()
        if not selected: return
        item=self.tree.item(selected)
        exp_id,date,desc,amount=item["values"]
        if exp_id=="": return
        try:
            amt_en=int(str(amount).translate(str.maketrans("၀၁၂၃၄၅၆၇၈၉","0123456789")))
        except:
            amt_en=amount
        new_desc=simpledialog.askstring("ပြင်မယ်","အသုံးအကြောင်းအရာ:",initialvalue=desc)
        new_amount=simpledialog.askstring("ပြင်မယ်","ပမာဏ:",initialvalue=amt_en)
        if new_desc and new_amount:
            try:
                amt=float(new_amount)
                self.db.update_expense(exp_id,new_desc,amt)
                self.refresh_daily()
                self.notice_var.set(f"{to_myanmar_num(int(amt))} ကျပ် ပြင်ပြီး ✔")
            except:
                messagebox.showerror("အမှား","ပမာဏမှန်မှန်ရေးပါ")

    def delete_entry(self):
        selected=self.tree.selection()
        if not selected: messagebox.showwarning("အမှား","Row ရွေးပါ"); return
        item=self.tree.item(selected)
        exp_id=item["values"][0]
        if exp_id=="": messagebox.showwarning("အမှား","စုစုပေါင်း / separator row မဖျက်ရပါ"); return
        if messagebox.askyesno("ဖျက်မည်","ဖျက်မှာ သေချာပါသလား?"):
            self.db.delete_expense(exp_id)
            self.refresh_daily()
            self.notice_var.set("Row ဖျက်ပြီး ✔")

    def refresh_daily(self):
        self.tree.delete(*self.tree.get_children())
        expenses=self.db.get_expenses(self.user_id)
        prev_date=None
        daily_total=0
        for exp_id,date_str,desc,amount in expenses:
            dt_obj=datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
            dt_disp=dt_obj.strftime("%d/%m/%y %H:%M")
            amt_disp=format_amount(amount)
            if prev_date and prev_date != dt_obj.date():
                self.tree.insert("",tk.END,values=("",f"စုစုပေါင်း {format_amount(daily_total)} ကျပ်","",""))
                self.tree.insert("",tk.END,values=("", "--------","--------",""))
                daily_total=0
            self.tree.insert("",tk.END,values=(exp_id,dt_disp,desc,amt_disp),tags=('evenrow' if prev_date and prev_date.day%2==0 else 'oddrow',))
            daily_total+=int(amount)
            prev_date=dt_obj.date()
        if prev_date:
            self.tree.insert("",tk.END,values=("",f"စုစုပေါင်း {format_amount(daily_total)} ကျပ်","",""))
        total_all=self.db.get_total(self.user_id)
        self.total_var.set(f"စုစုပေါင်း: {format_amount(total_all)} ကျပ်")

    # ---------- Month Functions ----------
    def close_month_ui(self):
        # Determine month to close based on last entry
        expenses=self.db.get_expenses(self.user_id)
        if not expenses: messagebox.showinfo("အချက်","မည်သည့် entry မရှိပါ"); return
        last_date=datetime.datetime.strptime(expenses[-1][1],"%Y-%m-%d %H:%M")
        year,last_month=last_date.year,last_date.month
        total=self.db.close_month(self.user_id,year,last_month)
        messagebox.showinfo("လချုပ်ပြီး ✔",f"{last_month}/{year} စုစုပေါင်း: {format_amount(total)} ကျပ်")
        self.refresh_daily()
        self.refresh_summary()

    def refresh_summary(self):
        self.summary_tree.delete(*self.summary_tree.get_children())
        months=self.db.get_month_summaries(self.user_id)
        for m_id,year,month,total in months:
            self.summary_tree.insert("",tk.END,values=(m_id,f"{month}/{year}",format_amount(total)))

    def show_month_details(self,event):
        selected=self.summary_tree.selection()
        if not selected: return
        item=self.summary_tree.item(selected)
        m_id,month_str,total=item["values"]
        year=int(month_str.split("/")[1])
        month=int(month_str.split("/")[0])
        details=self.db.get_expenses(self.user_id,year,month)
        if not details: messagebox.showinfo("အချက်","မည်သည့် entry မရှိပါ"); return
        top=tk.Toplevel(self.root)
        top.title(f"{month}/{year} အသေးစိတ်")
        tree=ttk.Treeview(top,columns=("date","desc","amount"),show="headings")
        tree.heading("date",text="နေ့စွဲ/အချိန်")
        tree.heading("desc",text="အသုံးအကြောင်းအရာ")
        tree.heading("amount",text="ပမာဏ",anchor="e")
        tree.column("amount",width=150,anchor="e")
        tree.pack(fill=tk.BOTH,expand=True)
        daily_total=0
        prev_date=None
        for _,date_str,desc,amt in details:
            dt_obj=datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
            dt_disp=dt_obj.strftime("%d/%m/%y %H:%M")
            amt_disp=format_amount(amt)
            tree.insert("",tk.END,values=(dt_disp,desc,amt_disp))
            daily_total+=int(amt)
        tree.insert("",tk.END,values=(f"လစုစုပေါင်း {format_amount(daily_total)} ကျပ်","",""))

    def export_selected_month(self):
        selected=self.summary_tree.selection()
        if not selected: messagebox.showwarning("အမှား","Month ရွေးပါ"); return
        item=self.summary_tree.item(selected)
        m_id,month_str,total=item["values"]
        year=int(month_str.split("/")[1])
        month=int(month_str.split("/")[0])
        details=self.db.get_expenses(self.user_id,year,month)
        if not details: messagebox.showinfo("အချက်","မည်သည့် entry မရှိပါ"); return
        fpath=filedialog.asksaveasfilename(defaultextension=".txt",filetypes=[("Text files","*.txt")])
        if not fpath: return
        with open(fpath,"w",encoding="utf-8") as f:
            for _,date_str,desc,amt in details:
                dt_obj=datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
                dt_disp=dt_obj.strftime("%d/%m/%y %H:%M")
                f.write(f"{dt_disp}\t{desc}\t{format_amount(amt)}\n")
            total_amt=sum(int(amt) for _,_,_,amt in details)
            f.write(f"\nစုစုပေါင်း: {format_amount(total_amt)} ကျပ်\n")
        messagebox.showinfo("Export ✔",f"Saved to {fpath}")

# ---------- Login ----------
class LoginWindow:
    def __init__(self,root,db):
        self.root=root
        self.db=db
        self.root.title("Login")
        self.root.geometry("300x150")
        tk.Label(root,text="Username").pack(pady=5)
        self.user_ent=tk.Entry(root)
        self.user_ent.pack(pady=5)
        tk.Label(root,text="Password").pack(pady=5)
        self.pass_ent=tk.Entry(root,show="*")
        self.pass_ent.pack(pady=5)
        self.show_var=tk.BooleanVar()
        tk.Checkbutton(root,text="Show Password",variable=self.show_var,command=self.toggle_password).pack()
        tk.Button(root,text="Login",command=self.try_login).pack(pady=10)

    def toggle_password(self):
        self.pass_ent.config(show="" if self.show_var.get() else "*")

    def try_login(self):
        u=self.user_ent.get()
        p=self.pass_ent.get()
        user_id=self.db.verify_user(u,p)
        if user_id:
            self.root.destroy()
            main=tk.Tk()
            ExpenseApp(main,self.db,user_id)
            main.mainloop()
        else:
            messagebox.showerror("အမှား","Username / Password မှားနေပါတယ်")

# ---------- Main ----------
if __name__=="__main__":
    db=Database()
    root=tk.Tk()
    LoginWindow(root,db)
    root.mainloop()
