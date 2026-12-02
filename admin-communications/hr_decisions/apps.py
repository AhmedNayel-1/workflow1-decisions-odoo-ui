#from django.apps import AppConfig


# class HrDecisionsConfig(AppConfig):
#     name = 'hr_decisions'

from django.apps import AppConfig

class HrDecisionsConfig(AppConfig):
    name = 'hr_decisions'

    def ready(self):
        import hr_decisions.signals  # ← السطر ده بس


    