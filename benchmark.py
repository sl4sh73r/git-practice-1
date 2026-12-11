"""Local throughput measurement, excludes network and initial database load."""
import time
from app import report
from storage import connect


def main():
    db = connect(":memory:")
    cfg = {f"s{i}":dict(title=str(i),target=99.5,rate=80) for i in range(100)}
    with db:
        db.executemany("INSERT INTO checks VALUES(?,?,?,100,200)",
                       ((name,t,"D" if t%1000<2 else "U") for name in cfg for t in range(10080)))
    for i in range(3):
        start = time.perf_counter()
        rows = report(db,cfg,10080,7)
        assert len(rows)==100 and all(r["minutes"]==22 for r in rows)
        print(f"100 services x 10080 checks | pass {i+1}: {time.perf_counter()-start:.3f} s")
    db.close()


if __name__ == "__main__":
    main()
