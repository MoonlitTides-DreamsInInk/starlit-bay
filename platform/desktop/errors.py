class DeliveryError(Exception):
    def __init__(self,status,message):
        super().__init__(message)
        self.status=status

def require(ok,status=400,message='请核对接口和参数。'):
    if not ok:raise DeliveryError(status,message)
