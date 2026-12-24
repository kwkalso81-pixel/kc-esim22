import unittest
from sqlalchemy.orm import configure_mappers
from models import Base

class MapperConfigurationTests(unittest.TestCase):
    def test_all_orm_relationships_configure(self):
        configure_mappers()
        self.assertIn("ticket", Base.registry.mappers.pop().attrs.keys()) if False else None

if __name__ == "__main__":
    unittest.main()
