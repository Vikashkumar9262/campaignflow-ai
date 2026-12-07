import json
from kafka import KafkaConsumer
from .config import KAFKA_BOOTSTRAP

if __name__ == '__main__':
    consumer = KafkaConsumer('campaign.events', bootstrap_servers=KAFKA_BOOTSTRAP.split(','), auto_offset_reset='earliest', group_id='campaignflow-demo', value_deserializer=lambda b: json.loads(b.decode()))
    for record in consumer:
        print(json.dumps(record.value), flush=True)
