from backend.database.database import engine
from backend.models import Base


def create_tables() -> None:
    Base.metadata.create_all(bind=engine)
    print("ERPilotDB tabloları başarıyla oluşturuldu.")


if __name__ == "__main__":
    create_tables()