from database import engine, Base
import models


def create_tables():
    Base.metadata.create_all(bind=engine)
    print("FlashGuard database tables updated successfully!")


if __name__ == "__main__":
    create_tables()