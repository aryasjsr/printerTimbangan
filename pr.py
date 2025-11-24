# importing time and sched module
from datetime import datetime
import sched, time
import pyodbc, serial

server = '192.168.3.17\SQLEXPRESS'
database = 'TIPS'
username = 'sa'
password = 'tki3c134'
cnxn = pyodbc.connect('DRIVER={ODBC Driver 17 for SQL Server};SERVER='+server+';DATABASE='+database+';UID='+username+';PWD='+ password)

def gettimbangan() :
    now = datetime.now()
    try:
        ser = serial.Serial(
            port='/dev/ttyUSB0',
            baudrate=9600,
            parity=serial.PARITY_ODD,
            stopbits=serial.STOPBITS_TWO,
            bytesize=serial.SEVENBITS
        )
        ReceivedString = ser.readline()
        ser.close()
        # ReceivedString = 85.9
    except:
        print("Error get serial data ", now)
        ReceivedString = 0

    try:
        cursor = cnxn.cursor()
        tsql = "UPDATE t_timbang_df SET Hasil = ?, Stat=0;"
        cursor.execute(tsql, ReceivedString)
        
    except pyodbc.Error as ex:
        sqlstate = ex.args[1]
        print(sqlstate,  ReceivedString, now)
        cursor = cnxn.cursor()
        tsql = "UPDATE t_timbang_df SET Hasil = ?, Stat=0;"
        cursor.execute(tsql)

# main function which will be initialized after n seconds.
def main(sc) :
    cursor = cnxn.cursor()    
    tsql = "SELECT Stat FROM t_timbang_df;"
    with cursor.execute(tsql):
        row = cursor.fetchone()
        a = str(row[0])        
        if a == 'True':
            gettimbangan()

sc = sched.scheduler()

n = 1
while n < 5:
    # Schedule the event to be executed in 5 seconds
    sc.enter(1, 1, main, (sc,))
    # Run the scheduler
    sc.run()
    n = n